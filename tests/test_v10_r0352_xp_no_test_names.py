"""R03-52 xp (XP-NO-TESTNAMES-01; routed ENG-R0352-14 = R0351.xp.XP-G7): AI Protection never shows internal test file names or test
function names to the customer. Before (bc0b96a6): the register's "checked by" column printed e.g. tests/test_v10_r0344_ya_behaviour.py::...
After: it says how many automated checks of the author cover the row (not independent), in EN and FR; the list of checks stays in the
product's own register (protection_answers.register) for evidence mapping, not on the page. Rendered through the real served page."""
import re
import subprocess
import sys

from v9.delta import protection_answers as PA


def _visible(html: str) -> str:
    t = re.sub(r"<[^>]+>", " ", html)                                                # text only, attributes dropped
    return t


def test_register_has_no_test_names_in_en_or_fr():
    for lang in ("en", "fr"):
        h = PA.register_html(lang)
        assert "tests/" not in h and "test_v10" not in h and ".py" not in h, lang     # neither text nor attribute
        n = sum(1 for r in PA.register(lang) if r["tests"])
        assert n > 0 and h.count('data-author-checks="') == n
    en = _visible(PA.register_html("en")); fr = _visible(PA.register_html("fr"))
    assert "automated checks by the author (not independent)" in en or "automated check by the author (not independent)" in en
    assert "vérification" in fr and "de l’auteur (pas indépendant" in fr


def test_served_protection_page_has_no_test_names(tmp_path):
    import os, signal, time, urllib.request
    ws = tmp_path / "ws"
    subprocess.run([sys.executable, "-B", "-m", "v9.delta", "practice-init", str(ws)], check=True, capture_output=True, timeout=180)
    p = subprocess.Popen([sys.executable, "-B", "-m", "v9.delta", "start", str(ws), "--port", "0"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        url = None; t0 = time.time()
        while url is None and time.time() - t0 < 60:
            m = re.search(r"(http://127\.0\.0\.1:\d+/)", p.stdout.readline() or "")
            url = m.group(1) if m else None
        assert url
        for lang in ("en", "fr"):
            page = urllib.request.urlopen(f"{url}protection?lang={lang}", timeout=30).read().decode()
            vis = _visible(page)
            assert not re.search(r"tests/test_\w+\.py|test_v10_\w+|::\w+Test|\.py::", vis), (lang, re.findall(r"\S*test_v10\S*", vis)[:3])
    finally:
        os.killpg(p.pid, signal.SIGINT); p.wait(timeout=30)
