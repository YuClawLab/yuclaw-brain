"""R03-31 W02: v9.brief display reveal of invisible/control/bidi characters on the real routes (HTTP pages, packet brief.html,
CLI text mode) with adversarial FICTIONAL text, while stored text, text-view digests, posted-back values and link targets stay
exact. Display hardening only: this is not a claim that every parser or document is safe."""
import hashlib, html, json, pathlib, re, subprocess, sys, tempfile, threading, unittest, zipfile

from tests.test_v8_workbench_server import Client
from v8.workbench import server as S
from v9.brief import packet, reducer
from v9.brief.sidecar import Sidecar

R = pathlib.Path(__file__).resolve().parents[1]
CID = "ZZFX-FY2026-REV-GUIDE--FIX-COMMIT-001-base"
RLO, ZWSP, ZWJ, SHY, BOM, TAG, ESC, BEL, NBSP, NNBSP = "‮", "​", "‍", "­", "﻿", "\U000e0041", "\x1b", "\x07", " ", " "
ADV = (f"Revenue guidance (fictional) fell to 110{NBSP}millions USD; la société prévoit 1{NNBSP}234,5 k$ à l’été. "
       f"Label {RLO}gpj.exe{ZWSP} reads reversed. Terminal {ESC}[31mred{ESC}[0m and bell{BEL}. Hidden{ZWJ}join, soft{SHY}hyphen, {BOM}bom and tag{TAG}. "
       "Inert <script>alert(1)</script> &amp; =HYPERLINK(\"http://x\").\r\nSecond line kept.")
CODES = ("[U+202E]", "[U+200B]", "[U+200D]", "[U+00AD]", "[U+FEFF]", "[U+E0041]", "[U+001B]", "[U+0007]")


class BriefReveal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = pathlib.Path(tempfile.mkdtemp(prefix="wb-r0331-w02-"))
        cls.srv = S.WorkbenchServer(cls.tmp / "A", 0, candidate_commit="cand-test"); threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        S.Handler.log_message = lambda *a, **k: None
        cls.c = Client(cls.srv.server_address[1]); cls.c.post("/fixtures/load", {"fixture": "001_base"})
        st, h, _ = cls.c.post("/brief/import", {"claim": CID, "text": ADV, "provenance": "R03-31 W02 adversarial fictional text", "lang": "en", "ui_lang": "en"})
        assert st == 303, st
        cls.bid = re.search(r"brf-[0-9a-f]{12}", h["Location"]).group(0)
        cls.view = reducer.brief_view(cls.srv.ws, Sidecar(cls.srv.ws), cls.bid, None, "en")

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def page(self, q=""):
        st, _, body = self.c.req("GET", f"/brief/{self.bid}{q}"); self.assertEqual(st, 200); return body.decode("utf-8")

    def test_stored_text_and_digest_stay_exact(self):
        self.assertEqual(self.view["text"], ADV)
        sha = self.view.get("text_view", {}).get("view_sha256") if isinstance(self.view.get("text_view"), dict) else None
        if sha:
            self.assertEqual(sha, hashlib.sha256(ADV.encode("utf-8")).hexdigest())

    def test_page_reveals_and_keeps_french_and_layout(self):
        for q in ("", "?lang=fr", "?s=1"):
            p = re.sub(r'(<textarea[^>]*name="text"[^>]*>).*?(</textarea>)', r"\1\2", self.page(q), flags=re.S)   # the edit box keeps the exact text (posted back)
            for code in CODES:
                self.assertIn(code, p, (q, code))
            for raw in (RLO, ZWSP, ZWJ, SHY, BOM, TAG, ESC, BEL):
                self.assertNotIn(raw, p, (q, hex(ord(raw))))
            self.assertIn(NBSP, p); self.assertIn(NNBSP, p); self.assertIn("société prévoit", p); self.assertIn("l’été", p)
            self.assertNotIn("<script>alert", p); self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt; &amp;amp;", p)   # inert, escaped exactly once
            self.assertNotIn("[U+000D]", p); self.assertNotIn("\\u202e", p)                                             # CRLF is layout; one notation only

    def test_edit_box_posts_back_the_exact_text(self):
        p = self.page()
        box = html.unescape(re.search(r'<textarea[^>]*name="text"[^>]*>(.*?)</textarea>', p, re.S).group(1))
        self.assertEqual(box, ADV)                                                       # before R03-31 the box held "\\u202e"-style text
        self.assertIn('data-reveal-count="', p)
        st, h, _ = self.c.post(f"/brief/{self.bid}/edit", {"version": self.view["version_id"], "ui_lang": "en", "text": box, "provenance": "unchanged save (fictional)"})
        self.assertIn(st, (303, 422))
        latest = reducer.brief_view(self.srv.ws, Sidecar(self.srv.ws), self.bid, None, "en")
        self.assertEqual(latest["text"], ADV)                                            # no version ever stores the revealed form

    def test_packet_html_reveals_text_members_exact_and_verify(self):
        r = packet.build_packet(self.srv.ws, Sidecar(self.srv.ws), self.bid, self.view["version_id"], op_id="t:r0331-w02-0001")
        with zipfile.ZipFile(r["zip_path"]) as z:
            htm = z.read("brief.html").decode("utf-8"); texts = {n: z.read(n) for n in z.namelist() if n.startswith("text/")}
            bj = json.loads(z.read("brief.json"))
        for code in CODES:
            self.assertIn(code, htm)
        self.assertNotIn(RLO, htm); self.assertNotIn(ESC, htm); self.assertNotIn("<script>alert", htm)
        self.assertIn(ADV.encode("utf-8"), list(texts.values())); self.assertEqual(bj["text"], ADV)
        v = packet.verify_packet(r["zip_path"]) if hasattr(packet, "verify_packet") else None
        if v is not None:
            self.assertEqual(v["result"], "SUCCESS", v.get("first_discrepancy"))

    def test_cli_text_mode_reveals_json_mode_exact(self):
        base = [sys.executable, "-m", "v9.brief", "show", "--workspace", str(self.tmp / "A"), "--brief", self.bid]
        txt = subprocess.run(base, cwd=R, capture_output=True, text=True, timeout=120)
        self.assertEqual(txt.returncode, 0, txt.stderr); self.assertNotIn(ESC, txt.stdout); self.assertNotIn(RLO, txt.stdout); self.assertIn("[U+001B]", txt.stdout)
        js = subprocess.run(base + ["--json"], cwd=R, capture_output=True, text=True, timeout=120)
        self.assertEqual(json.loads(js.stdout)["text"], ADV)

    def test_ordinary_text_renders_byte_identically(self):
        for s_ in ("La direction a abaissé ses prévisions — 115 millions USD, −4,35 %.", "Plain <b> & \"quoted\" text\twith tab\nand line"):
            self.assertEqual(packet._esc(s_), html.escape(s_, quote=True))
            from v9.brief import web as BW
            self.assertEqual(BW.esc(s_), html.escape(s_, quote=True)); self.assertEqual(BW.esc_exact(s_), html.escape(s_, quote=True))

    def test_claim_link_target_keeps_canonical_identity(self):
        p = self.page()
        self.assertIn(f'href="/claim/{CID}"', p)


if __name__ == "__main__":
    unittest.main()
