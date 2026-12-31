from tools.check_site_walk import DOCS, PRODUCT_PAGES, RE_SYMBOL_HOME, STATIC_MARK, product_findings


def test_static_product_headers_and_disclosures():
    for name in PRODUCT_PAGES:
        text = (DOCS / name).read_text()
        assert RE_SYMBOL_HOME.search(text)
        assert not product_findings(name, text)
        for required in ('href="security.html#pqc"', 'href="security.html#guard"',
                         STATIC_MARK, 'FIPS 140-3'):
            assert product_findings(name, text.replace(required, "")), required
        assert not RE_SYMBOL_HOME.search(text.replace('href="index.html"', 'href="wrong.html"'))
