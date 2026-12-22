"""Three-view local workbench for the delta layer: Task setup · Change review · Evidence & export. EN/FR.

stdlib http.server, loopback only (127.0.0.1 / ::1, refused otherwise), Host and Origin checks, a per-process CSRF token
on every POST, a strict no-script CSP, every value HTML-escaped. Approve/reject and fact decisions go through
owner_view: the exact payload is previewed and only a separate confirmation writes (no password: a private single-user
tool by owner decision; a stale proposal is refused with the reason shown). Export writes only into the out directory
fixed at server start (no path is accepted from the browser).

    python3 -m v9.delta serve --workspace DIR --out DIR [--port 8766]
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import secrets
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from v9.delta import export, model, proposal as prop
from v9.delta.contracts import DeltaRefusal
from v9.delta.contracts import UNSUPPORTED_VERSION as _UNSUPPORTED  # R03-42 wj
from v9.delta.store import DeltaStore, new_op_id
from v9.delta.brief import fr_numbers as brief_fr
from v9.delta import desk as _desk
from decimal import Decimal as _D

LOOPBACK = ("127.0.0.1", "::1")
APP_ID = "yuclaw-delta-workbench"
NF_BACK = {"en": "Open the research desk", "fr": "Ouvrir le bureau de recherche"}                          # R03-44 yj (YJ-404-01)
NF_BRIEF = {"en": "Open the brief", "fr": "Ouvrir la note"}
CSP = "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
_FACTS_INSTR_FR = ("Chaque élément exige une décision du propriétaire. Rien ici n’est approuvé. CORRIGÉ et REJETÉ exigent une catégorie d’erreur. "
                   "Seule une décision enregistrée par le propriétaire compte comme étiquette d’évaluation.")   # R03-49 lead (R0349-LEAD-FR-WORKBENCH-01): display only
S = {"en": {"title": "YUCLAW model-change workbench", "setup": "1 · Task setup", "review": "2 · Change review", "export": "3 · Evidence & export",
            "task": "Task", "issuers": "Issuers", "asof": "As-of cutoff", "rights": "Permitted source rights", "storage": "Local storage / egress", "providers": "Permitted model providers",
            "budget": "Hard task budget", "mapping": "Model mapping", "proposals": "Proposals", "state": "State", "changed": "What changed", "why": "Effect on cash per share",
            "unknown": "Unknown", "reverse": "What would reverse it", "counter": "Counterevidence", "approve": "Approve", "reject": "Reject", "more": "Request more evidence",
            "reviewer": "Reviewer label (not authenticated)", "reason": "Reason", "minutes": "Review minutes", "submit": "Preview this decision (a separate confirmation writes it)", "build": "Build changes.xlsx + evidence packet",
            "verify": "Verify packet", "exports": "Exports", "limits": "Limits", "none": "none", "refused": "Refused", "recorded": "Recorded", "fictional": "FICTIONAL DATA — synthetic fixture",
            "year": "Year", "before": "Before", "after": "After", "delta": "Delta", "assumption": "Assumption", "status": "Status", "lang": "Français",
            "guarantee": "This product lists prior versions, reviews, decisions and exports and never rewrites them; recomputation creates a new draft and never touches a workbook. The ledger’s digest chain shows a record changed, removed or moved inside it, not a deleted last record or a ledger rewritten as a whole.",
            "impact": "Source revision impact", "versions": "Versions", "dep_facts": "Dependent facts", "dep_assumptions": "Dependent assumptions", "dep_rows": "Affected model rows",
            "dep_props": "Dependent proposals", "dep_exports": "Exports", "action": "Next action", "dependency": "Dependency", "current": "Current", "superseded": "Superseded",
            "all_items": "All pending items (by priority)", "batch": "Batch 01", "proposed_reading": "Proposed reading", "competing": "Competing interpretation", "affected": "Affected model result",
            "order_note": "Order = priority (cash-bridge relevance, quantified competing reading, magnitude, uncertainty); it decides nothing.",
            "brief": "Brief", "scenario": "Scenario calculator", "sc_default": "Default (no put, no conversion)", "sc_scenario": "Your scenario", "sc_change": "Change",
            "sc_put": "Put fraction", "sc_conv": "Convert fraction", "sc_settle": "Share-settled fraction", "sc_option": "Purchasers' option exercised", "sc_price": "Share price at conversion (blank = capped call not applied)",
            "sc_run": "Recalculate", "sc_export": "Download assumptions and results (xlsx)", "sc_sources": "Source trail", "sc_note": "Fractions are your assumptions, not probabilities. Operating cash and capex are not modelled: no cash-after-operations figure is shown.",
            "facts": "Fact review queue", "decision_f": "Decision", "corrected": "Corrected value (only for CORRECTED)", "errclass": "Error class (CORRECTED / REJECTED)", "role": "Role",
            "passage": "Source passage", "uncert": "Uncertainty", "proposed": "Proposed value", "nofacts": "No unreviewed facts.",
            "local_only": "Local single-user tool on loopback. Labels are not identities; hashes are not truth; figures are model sensitivities, not forecasts or advice."},
     "fr": {"title": "Atelier YUCLAW des changements de modèle", "setup": "1 · Paramétrage de la tâche", "review": "2 · Revue des changements", "export": "3 · Preuves et export",
            "task": "Tâche", "issuers": "Émetteurs", "asof": "Date de coupure", "rights": "Droits de source autorisés", "storage": "Stockage local / sortie de données", "providers": "Fournisseurs de modèles autorisés",
            "budget": "Budget strict de la tâche", "mapping": "Correspondance du modèle", "proposals": "Propositions", "state": "État", "changed": "Ce qui change", "why": "Effet sur la trésorerie par action",
            "unknown": "Inconnu", "reverse": "Ce qui l'inverserait", "counter": "Contre-preuves", "approve": "Approuver", "reject": "Rejeter", "more": "Demander davantage de preuves",
            "reviewer": "Libellé du réviseur (non authentifié)", "reason": "Motif", "minutes": "Minutes de revue", "submit": "Prévisualiser cette décision (une confirmation distincte l'enregistre)", "build": "Produire changes.xlsx + dossier de preuves",
            "verify": "Vérifier le dossier", "exports": "Exports", "limits": "Limites", "none": "aucun", "refused": "Refusé", "recorded": "Enregistré", "fictional": "DONNÉES FICTIVES — jeu synthétique",
            "year": "Année", "before": "Avant", "after": "Après", "delta": "Écart", "assumption": "Hypothèse", "status": "Statut", "lang": "English",
            "guarantee": "Les versions antérieures, revues, décisions et exports sont listés et jamais réécrits par ce produit\u00a0; un recalcul crée un nouveau brouillon et ne modifie jamais un classeur. La chaîne d’empreintes du registre révèle un enregistrement modifié, retiré ou déplacé à l’intérieur, pas un dernier enregistrement supprimé ni un registre entièrement réécrit.",
            "impact": "Impact d'une révision de source", "versions": "Versions", "dep_facts": "Faits dépendants", "dep_assumptions": "Hypothèses dépendantes", "dep_rows": "Lignes du modèle touchées",
            "dep_props": "Propositions dépendantes", "dep_exports": "Exports", "action": "Action suivante", "dependency": "Dépendance", "current": "Actuel", "superseded": "Remplacé",
            "all_items": "Tous les éléments en attente (par priorité)", "batch": "Lot 01", "proposed_reading": "Lecture proposée", "competing": "Interprétation concurrente", "affected": "Résultat du modèle touché",
            "order_note": "Ordre = priorité (pertinence pour le pont de trésorerie, lecture concurrente chiffrée, ampleur, incertitude) ; il ne décide rien.",
            "brief": "Note", "scenario": "Calculateur de scénario", "sc_default": "Par défaut (ni vente ni conversion)", "sc_scenario": "Votre scénario", "sc_change": "Écart",
            "sc_put": "Part vendue (put)", "sc_conv": "Part convertie", "sc_settle": "Part réglée en actions", "sc_option": "Option des acquéreurs exercée", "sc_price": "Cours à la conversion (vide = capped call non appliqué)",
            "sc_run": "Recalculer", "sc_export": "Télécharger hypothèses et résultats (xlsx)", "sc_sources": "Traçabilité des sources", "sc_note": "Les parts sont vos hypothèses, pas des probabilités. Trésorerie d'exploitation et investissements non modélisés : aucun chiffre de trésorerie après exploitation.",
            "facts": "File de revue des faits", "decision_f": "Décision", "corrected": "Valeur corrigée (seulement pour CORRECTED)", "errclass": "Classe d'erreur (CORRECTED / REJECTED)", "role": "Rôle",
            "passage": "Passage source", "uncert": "Incertitude", "proposed": "Valeur proposée", "nofacts": "Aucun fait en attente de revue.",
            "local_only": "Outil local mono-utilisateur sur l'interface de bouclage. Un libellé n'est pas une identité ; un hachage n'est pas une vérité ; les chiffres sont des sensibilités du modèle, ni prévisions ni conseils."}}


def _C(lang) -> str:
    """A colon in the page's typography (French: a no-break space before it)."""
    return "\u00a0:" if lang == "fr" else ":"


def t(k, lang):
    return S.get(lang, S["en"])[k]


def safe_href(u):
    from v9.delta.textsafe import safe_href as _sh
    return _sh(u)


def esc(v) -> str:
    """Display escaping with suspicious characters made visible (textsafe.reveal)."""
    from v9.delta.textsafe import reveal
    return html.escape(reveal("" if v is None else str(v)), quote=True)


def esc_exact(v) -> str:
    return html.escape("" if v is None else str(v), quote=True)


def page(lang, active, body, flash=None, brief=False, switch=None) -> bytes:
    other = "fr" if lang == "en" else "en"
    nav = "".join(f'<a class="{"on" if k == active else ""}" href="/{k}?lang={lang}">{esc(t(k, lang))}</a>' for k in (("brief",) if brief else ()) + ("setup", "review", "export"))
    fl = f'<p class="flash">{esc(flash)}</p>' if flash else ""
    return (f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{esc(t("title", lang))}</title><style>'
            ':root{--bg:#fff;--fg:#1a1a1a;--mut:#5a5a5a;--line:#d8d8d8;--acc:#0b5cad;--warn:#8a4b00;--bad:#a1121a}'
            '@media (prefers-color-scheme:dark){:root{--bg:#141414;--fg:#ececec;--mut:#a8a8a8;--line:#3a3a3a;--acc:#7fb3ff;--warn:#f0b35a;--bad:#ff8a8a}}'
            'body{background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;margin:0 auto;max-width:1100px;padding:0 16px 48px}'
            'nav{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0;border-bottom:1px solid var(--line);padding-bottom:8px}nav a{color:var(--acc);text-decoration:none;padding:4px 8px;border-radius:6px}nav a.on{background:var(--acc);color:var(--bg)}'
            'table{border-collapse:collapse;width:100%;display:block;overflow-x:auto}td,th{border-bottom:1px solid var(--line);padding:4px 8px;text-align:left;vertical-align:top;white-space:nowrap}td.w{white-space:normal;min-width:16em}'
            '.banner{border-left:4px solid var(--warn);padding:6px 10px}.num{text-align:right;font-variant-numeric:tabular-nums}.tag{font-size:12px;border:1px solid var(--line);border-radius:4px;padding:0 4px}'
            'ul.conclusion li{margin:6px 0}'
            '@media (max-width:640px){td,th{white-space:normal;padding:3px 4px}table{font-size:13px}td.num{white-space:nowrap}}'
            '.mut{color:var(--mut)}.flash{border-left:4px solid var(--warn);padding:6px 10px}.HIGH{color:var(--bad);font-weight:600}.MEDIUM{color:var(--warn)}'
            'form{margin:12px 0}label{display:block;margin:6px 0}input,select,textarea{font:inherit;color:var(--fg);background:var(--bg);border:1px solid var(--line);padding:4px;max-width:100%}button{font:inherit;padding:6px 12px}'
            'details{margin:8px 0}summary{cursor:pointer}</style></head><body>'
            f'<header><h1>{esc(t("title", lang))}</h1><p class="mut">{esc(t("local_only", lang))} · <a href="?{esc(urllib.parse.urlencode(dict(switch or {}, lang=other)))}">{esc(t("lang", lang))}</a></p></header>'
            f'<nav>{nav}</nav>{fl}<main>{body}</main></body></html>').encode("utf-8")


class DeltaServer(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):
        """R03-42 wj (R0342-WJ-EGRESS-01): http.server's server_bind() calls socket.getfqdn() on the bound address, a reverse name
        lookup of 127.0.0.1 at every start (observed: one gethostbyaddr, two connects to the local name-service socket). The server
        only ever binds a literal loopback address and never uses the name, so it binds without the lookup."""
        import socketserver
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = host; self.server_port = port

    def __init__(self, workspace, out_dir, host="127.0.0.1", port=8766, batch_file=None, brief_dir=None, desk_dir=None, listen_fd=None):
        if host not in LOOPBACK:
            raise ValueError(f"refused: the delta workbench binds loopback only (got {host!r})")
        self.store = DeltaStore(workspace, create=False)
        self.out_dir = export._safe_out(f"{out_dir}/placeholder").parent
        self.csrf = secrets.token_urlsafe(32)
        self.instance = secrets.token_hex(8)
        self.cache_scope = "server:" + self.instance + ":" + hashlib.sha256(f"{self.store.root}|{desk_dir or ''}".encode("utf-8", "surrogatepass")).hexdigest()[:16]
        self.brief_dir = None; self.brief = None; self.scenario_inputs = None
        if brief_dir:
            import json as _json, pathlib as _pl
            self.brief_dir = _pl.Path(brief_dir).resolve(); self.brief = _json.loads((self.brief_dir / next(p.name for p in self.brief_dir.glob("*_brief.json"))).read_text())
            sc = list(self.brief_dir.glob("*_scenario_inputs.json"))
            self.scenario_inputs = _json.loads(sc[0].read_text()) if sc else None
        self.desk = None
        if desk_dir:
            from v9.delta.desk import Desk
            self.desk = Desk(desk_dir)                                       # customer interface (research desk, scenarios, exports)
        self.batch = None
        if batch_file:
            import json as _json, pathlib as _pl
            self.batch = _json.loads(_pl.Path(batch_file).read_text())        # read-only worklist; decisions are still recorded only via /review/fact
        if listen_fd is None:
            super().__init__((host, port), Handler)
        else:
            # R03-50 wa: the macOS private server (macpriv child) adopts the loopback listener its launcher bound; this process is not
            # allowed to create sockets (no socket() call here: TCPServer.__init__ would make one)
            import socket as _socket
            import socketserver
            socketserver.BaseServer.__init__(self, (host, port), Handler)
            self.socket = _socket.socket(fileno=listen_fd)
            self.server_address = self.socket.getsockname()
            self.server_name, self.server_port = self.server_address[:2]


class Handler(BaseHTTPRequestHandler):
    server: DeltaServer

    def log_message(self, *a):          # no request logging (no credentials or customer text in logs)
        pass

    def handle(self):
        """R03-51 xp (XP-ISO-CACHE-SCOPE-01): parse results of the protected reader are reused only within this server instance and its
        workspace (and desk); another workspace served from the same process never gets an earlier job's result (isolation.cache_scope)."""
        from v9.delta import isolation as _iso
        with _iso.cache_scope(self.server.cache_scope):
            return super().handle()

    def _host_ok(self) -> bool:
        h = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
        return h in ("127.0.0.1", "localhost", "::1")

    # Referrer-Policy is same-origin, not no-referrer: under no-referrer a real browser sends "Origin: null" on its own
    # same-origin form POSTs, which the Origin check below must refuse (R03-9 rev2: found by the real-browser check).
    # Cross-site requests still carry no referrer and an opaque origin, and are refused.
    def _restarts(self, body, ctype: str):
        """R03-40 wa: every HTML page of a workspace whose history was restarted after a loss says so (EN/FR), permanently."""
        d = getattr(self.server, "desk", None)
        if d is None or not isinstance(body, (bytes, bytearray)) or not ctype.startswith("text/html") or b"data-history-restart=" in body:
            return body
        from v9.delta import history_restart as _hr
        try:
            html = _hr.notice_html(d.root, "fr" if b'lang="fr"' in body[:400] else "en", getattr(d, "store", None))
        except OSError:                                                          # an unreadable acknowledgement folder: the page itself is answered
            return body
        if not html:
            return body
        out = body if isinstance(body, bytes) else bytes(body); ban = html.encode("utf-8")
        i = out.find(b'<main id="main" tabindex="-1">')
        new = (out[:i + 30] + ban + out[i + 30:]) if i >= 0 else (out.replace(b"<body>", b"<body>" + ban, 1) if b"<body>" in out else ban + out)
        if isinstance(body, _desk.RefusedPage):
            r = _desk.RefusedPage(new); r.status = body.status; return r
        return new

    def _prep(self, body: bytes, ctype: str) -> bytes:
        """R03-23: a research-preparation workspace marks every HTML page and download visibly, and JSON downloads structurally."""
        d = getattr(self.server, "desk", None)
        if d is None or not isinstance(body, (bytes, bytearray)):
            return body
        from v9.delta import prep as _pp
        rec = _pp.record(d.root, purpose="page")                                    # R0340-ERR-01: a page view, not an export
        if not rec:
            return body
        if ctype.startswith("text/html"):
            if b'data-preparation="RESEARCH_PREPARATION"' in body:
                return body
            ban = _pp.banner_html("fr" if b'lang="fr"' in body[:400] else "en").encode("utf-8")
            for anchor in (b"<main", b"<body>", b"<h1"):
                if anchor in body:
                    i = body.index(anchor) + (len(anchor) if anchor == b"<body>" else 0)
                    return body[:i] + ban + body[i:]
            return ban + body
        if ctype.startswith("application/json"):
            import json as _json
            try:
                o = _json.loads(body)
            except ValueError:
                return body
            if isinstance(o, dict) and "research_preparation" not in o:
                o["research_preparation"] = rec
                return _json.dumps(o, ensure_ascii=False, indent=1).encode("utf-8")
        return body

    def _send(self, code, body: bytes, ctype="text/html; charset=utf-8"):
        if code == 200 and isinstance(body, _desk.RefusedPage):                 # R03-39 W02: a page that is only a refusal is not a 200 answer
            code = body.status
        if code >= 400 and ctype.startswith("text/html") and isinstance(body, (bytes, bytearray)) and b"data-saved" not in body and (_stored_data_refusal(body, code)
                                                                                                                                 or (self.command == "POST" and b"data-refusal=" in body)):
            body = _with_saved_line(self, bytes(body))                         # R03-40 lead: every stored-data refusal page says whether anything was saved;
                                                                                # R03-45 zg (ZG-D04): so does every refused form (measured, never a bare claim)
        body = self._prep(body, ctype)
        body = self._restarts(body, ctype)
        if ctype.startswith("text/html") and getattr(self.server, "brief", None) is not None and b"<nav>" in body and b'href="/brief?' not in body:
            lang = b"fr" if b'lang="fr"' in body[:400] else b"en"
            body = body.replace(b"<nav>", b'<nav><a href="/brief?lang=' + lang + b'">' + (b"Note" if lang == b"fr" else b"Brief") + b"</a>", 1)
        self.send_response(code)
        for k, v in (("Content-Type", ctype), ("Content-Security-Policy", CSP), ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "same-origin"), ("Cache-Control", "no-store"), ("Content-Length", str(len(body)))):
            self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)

    def _not_found(self, lang=None):
        """R03-44 yj (YJ-404-01): an address that is no page (a mistyped or out-of-date link, a download that is not offered) answered a bare
        English 'not found' in both languages, with no next action. It is now the typed refusal page (R03-39 W02 contract): 404, the request's
        language, what failed, that nothing was saved, and a link back to the research desk (or the brief, on a brief-only server)."""
        if lang is None:
            try:
                lang = self._q()[2]
            except Exception:                                                   # noqa: BLE001 -- a malformed address still gets the page
                lang = "en"
        L_ = "fr" if lang == "fr" else "en"
        back = ("/desk", NF_BACK[L_]) if getattr(self.server, "desk", None) is not None or getattr(self.server, "brief", None) is None else ("/brief", NF_BRIEF[L_])
        path = self.path.split("?", 1)[0].split("#", 1)[0]; cur = getattr(_desk.LANG_PATH, "cur", None)
        if re.fullmatch(r"/[A-Za-z0-9._~-]+(?:/[A-Za-z0-9._~-]+)*/?", path) and len(path) <= 120:   # R03-45 zg (ZG-D05): the switch reopens the same address
            _desk.LANG_PATH.cur = path                                          # (a plain path only; anything else switches to the desk)
        try:
            return self._send(404, _desk.shell(lang, "YUCLAW", "desk", _desk.refusal_html(DeltaRefusal("PAGE_NOT_FOUND", "there is no page at this address"), lang, back)))
        finally:
            _desk.LANG_PATH.cur = cur

    def _q(self):
        u = urllib.parse.urlsplit(self.path); q = urllib.parse.parse_qs(u.query)
        lang = q.get("lang", ["en"])[0]
        return u.path, q, (lang if lang in S else "en")

    def do_GET(self):
        if not self._host_ok():
            return self._send(400, b"bad host")
        path, q, lang = self._q()
        if path == "/healthz":                 # identity for launch checks: app, workspace, pid, per-process instance id
            import json as _json, os as _os
            body = _json.dumps({"app": APP_ID, "workspace": str(self.server.store.root), "pid": _os.getpid(), "instance": self.server.instance,
                                "port": self.server.server_address[1], "journal_tip": self.server.store.tip(),
                                "desk": str(self.server.desk.root) if self.server.desk else None}).encode("utf-8")
            return self._send(200, body, "application/json")
        fs_id = None; self._fs_id = None
        legacy_sc = path in ("/scenario", "/scenario/export") and self.server.scenario_inputs is not None and self.server.desk is None   # R03-52 xj (XJ-PRG-01)
        if (self.server.desk is not None or legacy_sc) and q.get("fs"):                       # R03-52 xp (XP-GETFORM-PRG-01): a read-only form's answer by its id
            from v9.delta import formstate as _fs
            fs_id = q["fs"][0]
            kept = _fs.store_for(self.server).get(fs_id, path, root=getattr(self.server.desk, "root", None))
            if kept is None:
                return self._send(410, _desk.shell(lang, "YUCLAW", "desk", _fs.gone_body(lang)))
            q = dict(kept); q["lang"] = [lang]; self._fs_id = fs_id
        if self.server.desk is not None and (path == "/" or path in _desk.ROUTES_GET or path.startswith("/files/")):
            _desk.LANG_PATH.req = (path, {"fs": [fs_id]} if fs_id else q)   # R03-42 wj (R0342-WJ-LANG-01): the language switch reopens this request
            _desk.LANG_PATH.form_csrf = self.server.csrf                     # (R03-52 xp: by the form's id only, never its typed values)
            try:
                return self.desk_get(path, q, lang)
            finally:
                _desk.LANG_PATH.req = None; _desk.LANG_PATH.cur = None; _desk.LANG_PATH.form_csrf = ""
        has_brief = self.server.brief is not None
        if path.startswith("/brief/download/") and has_brief:
            return self.download(path[len("/brief/download/"):])
        try:
            if path == "/brief" or (path == "/" and has_brief):
                if not has_brief:
                    return self._not_found(lang)
                from v9.delta import brief as _brief
                body = _brief.render_html(self.server.brief, lang, download_href=lambda n: f"/brief/download/{urllib.parse.quote(n)}")
                if self.server.scenario_inputs is not None:
                    body = body.replace("<h2>", f'<p><a href="/scenario?lang={lang}"><b>{esc(t("scenario", lang))} →</b></a></p><h2>', 1)
                return self._send(200, page(lang, "brief", body, brief=True))
            if path in ("/scenario", "/scenario/export") and self.server.scenario_inputs is not None:
                from v9.delta import scenario as _sc
                inputs = self.server.scenario_inputs; a = self._scenario_assumptions(q, inputs)
                try:
                    before, after = _sc.compute(inputs, {}), _sc.compute(inputs, a)
                except DeltaRefusal as exc:
                    return self._send(400, page(lang, "brief", self.v_scenario(lang, q, None, None, _desk.refusal_line(exc, lang)), brief=True, switch=self._sc_switch()))   # R03-40 wb
                if path == "/scenario/export":
                    data = _sc.export_xlsx(inputs, before, after); self.send_response(200)
                    for k, v in (("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"), ("Content-Disposition", 'attachment; filename="scenario_results.xlsx"'), ("Cache-Control", "no-store"), ("Content-Length", str(len(data)))):
                        self.send_header(k, v)
                    self.end_headers(); self.wfile.write(data); return
                return self._send(200, page(lang, "brief", self.v_scenario(lang, q, before, after, None), brief=True, switch=self._sc_switch()))
            if path in ("/", "/setup"):
                return self._send(200, page(lang, "setup", self.v_setup(lang), brief=has_brief))
            if path == "/owner":
                from v9.delta import owner_view as _ov
                return self._send(200, _ov.v_owner(self.server.store.root, lang))
            if path == "/review":
                return self._send(200, page(lang, "review", self.v_review(lang, q.get("p", [None])[0])))
            if path == "/review/impact":
                return self._send(200, page(lang, "review", self.v_impact(lang, q.get("source", [None])[0])))
            if path == "/review/facts":
                return self._send(200, page(lang, "review", self.v_facts(lang, q.get("entity", [None])[0], batch=q.get("batch", [None])[0] == "1")))
            if path == "/export":
                return self._send(200, page(lang, "export", self.v_export(lang)))
        except DeltaRefusal as exc:
            from v9.delta.contracts import READ_FAILURES as _RF
            if exc.code in _RF:                                                  # IR40-04: a stored-data failure (E_CHAIN, a damaged ledger line) is the
                raise                                                            # typed page with its status and next action (_guarded), not a 400 flash
            return self._send(400, page(lang, "review", "", f"{t('refused', lang)}{_C(lang)} {_desk.refusal_line(exc, lang)}"))       # R03-40 wb: French meaning by code
        self._not_found()

    def _form_page(self):
        """R03-42 wj: the page a submitted form came from, as (path, params without lang/csrf/token), when the browser names a page of this
        server (Referrer-Policy is same-origin) that is a known GET page; else None. Never another host or port, never a refused value."""
        ref = self.headers.get("Referer") or ""
        try:
            u = urllib.parse.urlsplit(ref)
            if u.hostname in ("127.0.0.1", "localhost", "::1") and u.port == self.server.server_address[1] and re.fullmatch(r"/[A-Za-z0-9/._-]{0,80}", u.path or "") \
                    and ((u.path in _desk.ROUTES_GET and self.server.desk is not None) or u.path in ("/", "/owner", "/review", "/review/facts", "/export", "/setup")):   # IR42-308
                return u.path, dict([(k, v) for k, v in urllib.parse.parse_qsl(u.query) if k not in ("lang", "csrf", "token")][:60])
        except ValueError:
            return None
        return None

    def _form_expired(self, lang) -> bytes:
        """R03-42 wj (R0342-WJ-ERR-02): a form whose token does not match this server process (typically a page opened before YUCLAW was
        restarted, or a form from elsewhere) is refused before anything is read or written. The page says so in the page language, says
        nothing was saved, and links back to the page the form came from when the browser names a same-origin page (Referrer-Policy is
        same-origin), else to the research desk. The refused form's values are not echoed."""
        L = "fr" if lang == "fr" else "en"; fb = self._form_page(); back = (fb[0] + "?" + urllib.parse.urlencode(list(fb[1].items()) + [("lang", L)])) if fb else None
        W_ = FORM_EXPIRED[L]; c = "\u00a0:" if L == "fr" else ":"
        body = (f'<section role="alert" data-refusal="FORM_EXPIRED" aria-labelledby="h-fx"><h2 id="h-fx">{esc(W_["h"])}</h2><p>{esc(W_["what"])}</p>'
                f'<p data-saved><b>{esc(READ["saved"][L])}</b> {esc(W_["saved"])}</p><p data-next-action="FORM_EXPIRED"><b>{esc(READ["next"][L])}{c}</b> {esc(W_["next"])}</p></section>'
                f'<p><a href="{esc(back or f"/desk?lang={L}")}">{esc(W_["back"] if back else _desk.t("desk", L))}</a></p>')
        if self.server.desk is None:                                             # IR42-209: no research desk on this server: no desk links, home is "/"
            body = body.replace(f'href="{esc(f"/desk?lang={L}")}">{esc(_desk.t("desk", L))}', f'href="/?lang={L}">{esc("Accueil" if L == "fr" else "Home")}')
            return f'<!doctype html><html lang="{L}"><head><meta charset="utf-8"><title>{esc(W_["h"])}</title></head><body>{body}</body></html>'.encode("utf-8")
        try:
            return _desk.shell(L, W_["h"], "desk", body)
        except Exception:                                                        # noqa: BLE001 -- the shell reads workspace files; this page needs none
            return f'<!doctype html><html lang="{L}"><head><meta charset="utf-8"><title>{esc(W_["h"])}</title></head><body>{body}</body></html>'.encode("utf-8")

    def do_POST(self):
        if not self._host_ok():
            return self._send(400, b"bad host")
        origin = self.headers.get("Origin")
        if origin and urllib.parse.urlsplit(origin).hostname not in ("127.0.0.1", "localhost", "::1"):
            return self._send(403, b"cross-origin refused")
        n = int(self.headers.get("Content-Length") or 0)
        if n > 64 * 1024:
            return self._send(413, b"too large")
        multi = urllib.parse.parse_qs(self.rfile.read(n).decode("utf-8", "replace")); form = {k: v[0] for k, v in multi.items()}
        path, _q, lang = self._q()
        if not secrets.compare_digest(form.get("csrf", ""), self.server.csrf):
            return self._send(403, self._form_expired(lang))                   # R03-42 wj (R0342-WJ-ERR-02): a typed EN/FR page, not raw English text
        if self.server.desk is not None and path == "/lang/switch":                     # R03-43 xn (R0343-XN-PRIV-01): a page answering a form switches
            to = form.get("to", "")                                                     # language by POST, so what the user typed never enters a URL;
            if not (to == "/" or to in _desk.ROUTES_GET):                               # the same GET page is answered in the other language (read only)
                return self._refused(DeltaRefusal("LANG_SWITCH_TARGET", "this page cannot be reopened in the other language from this form; nothing was saved"), lang, "desk", status=400)
            q = {k: v for k, v in multi.items() if k not in ("csrf", "to", "lang")}
            _desk.LANG_PATH.req = (to, q)
            try:
                return self.desk_get(to, q, lang)
            finally:
                _desk.LANG_PATH.req = None; _desk.LANG_PATH.cur = None
        if (self.server.desk is not None or (self.server.scenario_inputs is not None and form.get("to") == "/scenario")) and path == "/form/view":   # R03-52 xp; xj: the legacy /scenario page too (XP-GETFORM-PRG-01): a read-only form with typed values:
            from v9.delta import formstate as _fs                                      # kept server-side under an opaque id, then POST-redirect-GET
            q = {k: v for k, v in multi.items() if k not in ("csrf", "to", "lang")}
            try:
                fs = _fs.store_for(self.server).put(form.get("to", ""), q)
            except ValueError:
                return self._send(400, _desk.shell(lang, "YUCLAW", "desk", _fs.bad_body(lang)))
            return self._redirect(form.get("to", "") + "?" + urllib.parse.urlencode({"fs": fs, "lang": "fr" if lang == "fr" else "en"}))
        if self.server.desk is not None and path == "/question":                        # R03-51 xp (XP-QBUILD-POST-01): the question builder's own form;
            from v9.delta import qpreview as _qp                                       # R03-52 xj (R0352-XJ-QPRG-01): what was typed is kept server-side
            q = {k: v for k, v in multi.items() if k not in ("csrf", "lang")}            # under an opaque id and the browser is sent to a GET page
            pv = _qp.store_for(self.server).put(q, lang)                               # (POST-redirect-GET): Back, Forward and reload never resubmit,
            return self._redirect("/question?" + urllib.parse.urlencode({"pv": pv, "lang": "fr" if lang == "fr" else "en"}))   # no typed value in any address
        if self.server.desk is not None and path == "/question/cancel":                 # R03-52 xj: cancel a preview (forgets what was typed)
            from v9.delta import qpreview as _qp
            r_ = _qp.store_for(self.server).cancel(form.get("pv", ""))
            return self._redirect(_desk.href("/question", "fr" if lang == "fr" else "en", {k: r_[k] for k in ("company", "pid") if r_.get(k)}))
        if self.server.desk is not None and path == "/history/restart/confirm":         # R03-40 wa: explicit, confirmed restart of a lost history
            from v9.delta import history_restart as _hr
            return self._send(200, _hr.post(self.server.desk, form, lang))
        if self.server.desk is not None and path == "/thesis/context/save":             # R03-15 S4 (isolated drafts only)
            from v9.delta import context_view as _cx
            r_ = _cx.post(self.server.desk, form, lang, self.server.csrf)
            return self._redirect(r_[1]) if r_[0] == "redirect" else self._send(r_[1], r_[2])
        if self.server.desk is not None and path == "/thesis/save":
            from v9.delta import thesis_view as _tv
            tkr = (form.get("company") or "").strip().upper()
            try:
                self.server.desk.company(tkr); r = _tv.save(self.server.desk, form)
                return self._redirect("/thesis?" + urllib.parse.urlencode({"company": tkr, "tid": r["thesis_id"], "v": r["version"], "lang": lang}))
            except (DeltaRefusal, ValueError) as exc:
                return self._refused(exc, lang, "desk", form=form)
        if self.server.desk is not None and path == "/inbox/import":
            from v9.delta import watch_adapter as _wa
            try:
                _wa.import_reports(self.server.desk.root, limit=int(form.get("limit") or 20))
                return self._redirect("/inbox?" + urllib.parse.urlencode({"lang": lang}) + "#watch")
            except (DeltaRefusal, ValueError) as exc:
                return self._refused(exc, lang, "desk", form=form)
        if self.server.desk is not None and path == "/review/workspace/action":
            from v9.delta import review_view as _rv
            try:
                _rv.action(self.server.desk, form)
                return self._redirect("/review/workspace?" + urllib.parse.urlencode({"lang": lang}) + "#g-INTERPRETATION")
            except (DeltaRefusal, ValueError) as exc:
                return self._refused(exc, lang, "desk", form=form)
        if self.server.desk is not None and path == "/notebook/save":
            from v9.delta import notebook_view as _nv
            try:
                r = _nv.save(self.server.desk, form)
                return self._redirect("/notebook?" + urllib.parse.urlencode({"nb": r["notebook_id"], "v": r["version"], "lang": lang}))
            except (DeltaRefusal, ValueError) as exc:
                return self._refused(exc, lang, "canada", form=form)
        if self.server.desk is not None and path == "/thesis/stress/save":
            from v9.delta import stress_view as _sv
            tkr = (form.get("company") or "").strip().upper()
            try:
                r = _sv.save(self.server.desk, form)
                return self._redirect("/thesis?" + urllib.parse.urlencode({"company": tkr, "tid": form.get("tid", ""), "v": form.get("v", ""), "gs": r["stress_id"], "lang": lang}) + "#ts")
            except (DeltaRefusal, ValueError) as exc:
                return self._refused(exc, lang, "desk", form=form)
        if self.server.desk is not None and path == "/workbook/apply":
            from v9.delta import workbook_view as _wv, thesis_view as _tvc
            tkr = (form.get("company") or "").strip().upper()
            if not _tvc.theses_for(self.server.desk, tkr):
                return self._not_found()
            return self._send(200, _wv.v_apply(self.server.desk, lang, form, csrf=self.server.csrf))
        if self.server.desk is not None and path in ("/review/scenario/save", "/review/scenario/revise"):   # R03-10 T2: draft research data, never a decision
            from v9.delta import review_view as _rv
            try:
                r = _rv.scenario_post(self.server.desk, path, dict(form, r_list=multi.get("r", [])))
                return self._redirect("/review/scenario?" + urllib.parse.urlencode({"id": r["scenario_id"], "rev": r["revision"], "lang": lang}))
            except (DeltaRefusal, ValueError) as exc:
                return self._refused(exc, lang, "desk", form=form)
        if self.server.desk is not None and path in ("/question/save", "/question/rebase/save"):       # R03-11 W2: drafts only
            from v9.delta import question_view as _qv
            try:
                if path == "/question/save" and form.get("pv"):                                          # R03-52 xj (R0352-XJ-QPRG-01): a preview is
                    from v9.delta import qpreview as _qp                                                 # confirmed once; a repeat opens the same draft
                    st_, loc = _qp.store_for(self.server).confirm(form["pv"], lambda: _qv.save_post(self.server.desk, form))
                    if loc is None:
                        return self._send(410, _qp.gone_page(lang, _qp.store_for(self.server).get(form["pv"])))
                    if st_ == _qp.SAVED:
                        loc = re.sub(r"([?&])saved=1\b", r"\1saved=same", loc)
                        loc = loc if "saved=same" in loc else loc + "&saved=same"
                    return self._redirect(loc + "&" + urllib.parse.urlencode({"lang": lang}))
                loc = (_qv.save_post if path == "/question/save" else _qv.rebase_post)(self.server.desk, form)
                return self._redirect(loc + "&" + urllib.parse.urlencode({"lang": lang}))
            except (DeltaRefusal, ValueError) as exc:
                return self._refused(exc, lang, "desk", form=form)
        if self.server.desk is not None and path == "/question/inverse/save":                           # R03-37 W02: a new draft question; the original stays
            from v9.delta import qinverse_view as _qi
            try:
                return self._redirect(_qi.save_post(self.server.desk, form) + "&" + urllib.parse.urlencode({"lang": lang}))
            except (DeltaRefusal, ValueError) as exc:
                return self._refused(exc, lang, "desk", form=form)
        if self.server.desk is not None and path.startswith("/project/content/"):                      # R03-37 W03: per-item content review (preview -> confirmation)
            from v9.delta import content_review_view as _crv
            r_ = _crv.post(self.server.desk, path, form, lang, self.server.csrf)
            return self._redirect(r_[1]) if r_[0] == "redirect" else self._send(*r_)
        if self.server.desk is not None and path.startswith("/project"):                               # R03-13: draft research only
            from v9.delta import project_view2 as _pv2
            _desk.LANG_PATH.cur = _post_page(path)                              # R03-43 xe: a refused form's page switches language on ITS page, not /projects
            try:
                res = _pv2.post(self.server.desk, path, form, multi, lang, self.server.csrf)
            finally:
                _desk.LANG_PATH.cur = None
            if res[0] == "redirect":
                return self._redirect(res[1])
            return self._send(res[1], res[2])
        if self.server.desk is not None and path == "/operations/cancel":                         # R03-11 W11: only the operation's own process
            from v9.delta import ops_view as _ov
            return self._send(*_ov.post(self.server.desk, path, form, lang, self.server.csrf))
        if self.server.desk is not None and path == "/workbook/map/save":                            # R03-11 W9: a draft mapping, not an approval
            from v9.delta import mapping_view as _mv
            try:
                r = _mv.save_post(self.server.desk, form)
                return self._redirect("/workbook/map?" + urllib.parse.urlencode({"company": form.get("company", ""), "tid": form.get("tid", ""), "wb": form.get("wb", ""), "mapping": r["id"], "lang": lang}))
            except (DeltaRefusal, ValueError) as exc:
                return self._refused(exc, lang, "thesis", form=form)
        if self.server.desk is not None and path in ("/review/board/save", "/review/board/rebase", "/review/board/note"):      # R03-11 W6: draft research only
            from v9.delta import board_view as _bdv
            try:
                r = {"/review/board/save": _bdv.save_post, "/review/board/rebase": _bdv.rebase_post, "/review/board/note": _bdv.note_post}[path](self.server.desk, form)
                rid = r["id"] if path != "/review/board/note" else r["body"]["board"]
                return self._redirect("/review/board?" + urllib.parse.urlencode({"id": rid, "lang": lang}))
            except (DeltaRefusal, ValueError) as exc:
                return self._refused(exc, lang, "desk", form=form)
        if self.server.desk is not None and path in ("/review/binding/preview", "/review/binding/apply", "/review/binding/note"):   # R03-11 W5
            from v9.delta import binding_view as _bv
            return self._send(*_bv.post(self.server.desk, path, form, lang, self.server.csrf))
        if self.server.desk is not None and path == "/thesis/priority/save":                         # R03-11 W4: a pinned draft analysis, never a fact acceptance
            from v9.delta import priority_view as _pv
            try:
                r = _pv.save_post(self.server.desk, form)
                return self._redirect("/thesis/priority?" + urllib.parse.urlencode({"id": r["id"], "company": form.get("company", ""), "lang": lang}))
            except (DeltaRefusal, ValueError) as exc:
                return self._refused(exc, lang, "desk", form=form)
        if self.server.desk is not None and path == "/review/correction/apply":                     # R03-11 W1: demonstrations in a marked isolated workspace only
            from v9.delta import correction_view as _cv
            try:
                r = _cv.apply_post(self.server.desk, form)
                return self._redirect("/review/correction?" + urllib.parse.urlencode({"id": form.get("id", ""), "applied": r["new_thesis_id"], "lang": lang}))
            except (DeltaRefusal, ValueError) as exc:
                return self._refused(exc, lang, "desk", form=form)
        if self.server.desk is not None and path in ("/workbook/preview", "/workbook/confirm"):      # R03-9: exact copy preview → one confirmation (no password)
            from v9.delta import workbook_view as _wv, thesis_view as _tvc
            if path == "/workbook/preview":
                if not _tvc.theses_for(self.server.desk, (form.get("company") or "").strip().upper()):
                    return self._not_found()
                return self._send(200, _wv.v_preview(self.server.desk, lang, form, self.server.csrf, ledger=self.server.store))
            code, body = _wv.v_confirm(self.server.desk, lang, form, self.server.csrf)
            return self._send(code, body)
        if self.server.desk is not None and path in ("/workspace/save", "/workspace/duplicate"):
            return self.desk_post(path, form, lang)
        if path in ("/owner/confirm", "/review/fact", "/review/decide"):          # every owner decision: preview → separate confirmation (owner_view)
            from v9.delta import owner_view as _ov
            code, body = _ov.post(self.server.store, path, form, lang, self.server.csrf)
            return self._send(code, body)
        try:
            if path == "/export/build":
                pid = form["proposal_id"]; safe = "".join(ch if ch.isalnum() else "_" for ch in pid)[:60]
                rec = export.build_packet(self.server.store, pid, f"{self.server.out_dir}/{safe}_{lang}_packet.zip", lang=lang, op_id=new_op_id("ui-export"))
                ver = export.verify_packet(rec["packet_path"])
                return self._send(200, page(lang, "export", self.v_export(lang), f"{t('recorded', lang)}{_frtypo.colon(lang)} {rec['packet_path']} · integrity={ver['integrity']} arithmetic={ver['arithmetic']} approval={ver['approval']}"))
        except (DeltaRefusal, KeyError) as exc:
            return self._send(409, page(lang, "review", self.v_review(lang, form.get("proposal_id")), f"{t('refused', lang)}{_C(lang)} " + (_desk.refusal_line(exc, lang) if isinstance(exc, DeltaRefusal) else (f"champ manquant\u00a0: {exc}" if lang == "fr" else f"missing field: {exc}"))))
        self._not_found()

    # ------------------------------------------------------------ customer desk
    def _redirect(self, location):
        self.send_response(303)
        for k, v in (("Location", location), ("Cache-Control", "no-store"), ("Content-Length", "0")):
            self.send_header(k, v)
        self.end_headers()

    def _bytes(self, data, ctype, filename):
        data = self._prep(data, ctype)
        filename = filename if filename.isascii() else re.sub(r"[^A-Za-z0-9._-]", "_", filename)     # a header must be ASCII; the on-disk name keeps its characters
        self.send_response(200)
        for k, v in (("Content-Type", ctype), ("Content-Disposition", f'attachment; filename="{filename}"'), ("Content-Security-Policy", CSP), ("X-Content-Type-Options", "nosniff"), ("Cache-Control", "no-store"), ("Content-Length", str(len(data)))):   # R03-38 W10: the policy also travels with downloads
            self.send_header(k, v)
        self.end_headers(); self.wfile.write(data)

    def _refused(self, exc, lang, active="desk", form=None, status=409):
        """R03-39 W02/T7: a refusal page in the page's language (code in data-refusal, a return link that keeps the language). A damaged or
        unreadable stored file caught by a handler's ValueError branch is re-raised to _guarded, which says what could not be opened."""
        if form is not None and _stored_fault(exc, form):
            raise exc
        if not isinstance(exc, DeltaRefusal):                                    # R03-40 wb: a malformed form is a typed refusal (was the generic French sentence + Python text)
            exc = DeltaRefusal("INPUT_INVALID", f"the submitted form is incomplete or not valid ({type(exc).__name__}: {str(exc)[:160]}); nothing was saved")
        back = {"canada": ("/canada", _desk.t("canada", lang))}.get(active, ("/desk", _desk.t("desk", lang)))
        fb = self._form_page() if self.command == "POST" else None                 # R03-42 wj (R0342-WJ-NA-04): "correct ... and save again" needs the form
        if fb:
            back = (fb[0], FORM_BACK["fr" if lang == "fr" else "en"], fb[1])
        return self._send(status, _desk.shell(lang, "YUCLAW", active, _desk.refusal_html(exc, lang, back)))

    def desk_get(self, path, q, lang):
        d = self.server.desk; tkr = (q.get("company", [""])[0] or "").strip().upper()
        try:
            if path in ("/", "/desk"):
                return self._send(200, _desk.v_desk(d, lang, q))
            if path == "/internal":
                return self._send(200, _desk.v_internal(d, lang))
            if path == "/packet":
                return self._send(200, _desk.v_packet(d, lang))
            if path.startswith("/canada"):
                from v9.delta import canada_view as _cv
                fn = {"/canada": _cv.v_list, "/canada/etf": _cv.v_etf, "/canada/compare": _cv.v_compare, "/canada/company": _cv.v_company}[path]
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, fn(d, lang, q))
                finally:
                    _desk.LANG_PATH.cur = None
            if path in ("/review/owner-packet", "/review/owner-packet.json"):
                from v9.delta import owner_review_packet as _orp
                if path.endswith(".json"):
                    return self._bytes(_orp.export_json(d, self.server.store), "application/json", "owner_review_packet_CNQ.json")
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _orp.v_packet(d, lang, q, self.server.store))
                finally:
                    _desk.LANG_PATH.cur = None
            if path == "/inbox/impact.json":                                 # R03-10 T6: live impact of one change card (writes nothing)
                from v9.delta import changes as _ch
                rec_ = next((r_ for r_ in _ch.ChangeStore(d.root / "changes").records() if r_["card_id"] == q.get("card", [""])[0]), None)
                if rec_ is None:
                    return self._send(404, b"no such change card")
                return self._bytes((json.dumps(_ch.impact(d, rec_["card"]), indent=1, ensure_ascii=False, default=str) + "\n").encode("utf-8"), "application/json", f'{rec_["card_id"]}_impact.json')
            if path == "/review/proposal":                                     # R03-30 W04: read-only review of an inert proposal (no provider, no write, no export)
                from v9.delta import proposal_view as _pr
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _pr.served(d, lang, q))
                finally:
                    _desk.LANG_PATH.cur = None
            if path == "/review/proposal/check":                               # R03-37 W06: a quoted proposal against its cited document version, position and context (reads only)
                from v9.delta import quotecheck_view as _qc
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _qc.v_check(d, lang, q))
                finally:
                    _desk.LANG_PATH.cur = None
            if path in ("/source", "/source.json"):                            # R03-10 T5: archived source at the stored passage (writes nothing, fetches nothing)
                from v9.delta import source_view as _sv
                if path.endswith(".json"):
                    return self._bytes(_sv.export(_sv.from_query(d, q)), "application/json", "source_reference.json")
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _sv.v_source(d, lang, q))
                finally:
                    _desk.LANG_PATH.cur = None
            if path in ("/project/content", "/project/content.json"):          # R03-37 W03: reads only
                from v9.delta import content_review_view as _crv
                _desk.LANG_PATH.cur = path
                try:
                    st_, out, ct, fn = _crv.get(d, path, lang, q, self.server.csrf)
                finally:
                    _desk.LANG_PATH.cur = None
                return self._bytes(out, ct, fn) if ct else self._send(st_, out)
            if path in _desk.ROUTES_FUNDING:                                   # R03-15: dated funding plans and complete forks (drafts only)
                from v9.delta import funding_view as _fu, fork_view as _fk, revision_view as _rv, etf_view as _ev, wbfund_view as _wf, etfcmp_view as _ec, holdings_view as _hv, events_view as _evn   # R03-26: ETF return comparison, holdings snapshots
                if path == "/project/funding.json":
                    body, ct, fn = _fu.funding_json(d, q); return self._bytes(body, ct, fn)
                if path == "/project/wbfund/file":
                    body, ct, fn = _wf.file(d, q); return self._bytes(body, ct, fn)
                from v9.delta import fterms_view as _ftv                         # R03-48 wf: debt terms / search / undated bounds (GET, read only)
                uviews = {**_ftv.VIEWS, "/project/funding": _fu.v_funding, "/project/funding/compare": _fu.v_compare, "/project/funding/recovery": _fu.v_recovery, "/project/funding/inverse": _fu.v_inverse, "/project/fork": _fk.v_fork, "/project/revisions": _rv.v_revisions, "/project/sensitivity": _rv.v_sensitivity, "/project/etf": _ev.v_etf, "/project/etfcmp": _ec.v_etfcmp, "/project/holdings": _hv.v_holdings, "/project/coverage": _ev.v_coverage, "/project/wbfund": _wf.v_wbfund, "/project/events": _evn.v_events}
                _desk.LANG_PATH.cur = path
                try:
                    out = uviews[path](d, lang, q, self.server.csrf)
                except DeltaRefusal as exc:
                    out = _desk.shell(lang, "YUCLAW", "projects", f'<p class="flash" role="alert" data-refusal="{_desk.esc(exc.code)}">{_desk.esc(_fu.refusal(exc, lang))}</p>{_desk.restart_link_html(exc, lang)}<p><a href="{_desk.esc(_desk.href("/projects", lang, {}))}">{_desk.esc(_desk.t("projects", lang))}</a></p>')
                    return self._send(_refusal_status(exc) if _refusal_status(exc) != 400 else 409, out)          # R03-39 W02: 404 for a record that is not there
                finally:
                    _desk.LANG_PATH.cur = None
                return self._send(200, out)
            if path in _desk.ROUTES_FINANCING:                                 # R03-14: financing alternatives (drafts only)
                from v9.delta import financing_view as _fv
                if path in ("/project/financing/brief.html", "/project/financing/brief.json"):
                    body, ct, fn = _fv.brief_export(d, q, "html" if path.endswith("html") else "json"); return self._bytes(body, ct, fn)
                if path == "/project/context.json":
                    body, ct, fn = _fv.context_json(d, q); return self._bytes(body, ct, fn)
                fviews = {"/project/financing": _fv.v_financing, "/project/financing/compare": _fv.v_compare, "/project/financing/trace": _fv.v_trace, "/project/financing/recovery": _fv.v_recovery, "/project/financing/brief": _fv.v_brief, "/project/financing/links": _fv.v_links,
                          "/project/financing/map": _fv.v_map, "/project/financing/import": _fv.v_import, "/project/context": _fv.v_context, "/project/support": _fv.v_support, "/project/received": _fv.v_received}
                _desk.LANG_PATH.cur = path
                try:
                    out = fviews[path](d, lang, q, self.server.csrf)
                except DeltaRefusal as exc:
                    out = _desk.shell(lang, "YUCLAW", "projects", f'<p class="flash" role="alert" data-refusal="{_desk.esc(exc.code)}">{_desk.esc(_fv.refusal(exc, lang))}</p>{_desk.restart_link_html(exc, lang)}<p><a href="{_desk.esc(_desk.href("/projects", lang, {}))}">{_desk.esc(_desk.t("projects", lang))}</a></p>')
                    return self._send(_refusal_status(exc) if _refusal_status(exc) != 400 else 409, out)          # R03-39 W02: 404 for a record that is not there
                finally:
                    _desk.LANG_PATH.cur = None
                if isinstance(out, tuple) and out[0] == "redirect":
                    return self._redirect(out[1])
                if isinstance(out, tuple) and out[0] == "status":                  # R03-48 lead: a page that names a record that is not there (404)
                    return self._send(out[1], out[2])
                return self._send(200, out)
            if path in _desk.ROUTES_PROJECT:                                   # R03-13: saved research projects (drafts only)
                from v9.delta import cite_view as _ci, project_view as _pv, project_view2 as _pv2   # R03-25: /project/cite
                if path in ("/project/plan.csv", "/project/plan.json"):
                    body, ct, fn = _pv2.plan_download(d, q, "csv" if path.endswith("csv") else "json"); return self._bytes(body, ct, fn)
                if path == "/project/workbook/file":
                    body, ct, fn = _pv2.workbook_file(d, q); return self._bytes(body, ct, fn)
                if path in ("/project/risks", "/project/risks.json"):                 # R03-43 xr: computed risk scan (reads only)
                    from v9.delta import riskscan_view as _rsv
                    if path == "/project/risks.json":
                        body, ct, fn = _rsv.risks_json(d, q); return self._bytes(body, ct, fn)
                views = {"/project/risks": _rsv.v_risks} if path == "/project/risks" else {}
                views.update({"/projects": _pv.v_projects, "/project": _pv.v_project, "/project/sources": _pv.v_sources, "/project/doc": _pv.v_doc, "/project/cite": _ci.v_cite, "/project/recon": _pv.v_recon, "/project/bridge": _pv2.v_bridge, "/project/calendar": _pv2.v_calendar, "/project/explore": _pv2.v_explore, "/project/plan": _pv2.v_plan, "/project/batch": _pv2.v_batch, "/project/conflicts": _pv2.v_conflicts, "/project/workbook": _pv2.v_workbook, "/project/checkpoints": _pv2.v_checkpoints, "/project/checkpoint": _pv2.v_checkpoint, "/project/compare": _pv2.v_compare, "/project/package": _pv2.v_package, "/project/report": _pv2.v_report, "/project/export": _pv2.v_export})
                _desk.LANG_PATH.cur = path
                try:
                    out = views[path](d, lang, q, self.server.csrf)
                finally:
                    _desk.LANG_PATH.cur = None
                if isinstance(out, tuple) and out[0] == "bytes":
                    return self._bytes(out[1], out[2], out[3])
                return self._send(200, out)
            if path == "/history/restart":                                     # R03-40 wa: preview of an explicit restart (reads only)
                from v9.delta import history_restart as _hr
                return self._send(200, _hr.v_restart(d, lang, q, self.server.csrf))
            if path == "/operations":                                          # R03-11 W11: operation state and diagnosis (reads only)
                from v9.delta import ops_view as _ov
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _ov.v_ops(d, lang, q, csrf=self.server.csrf))
                finally:
                    _desk.LANG_PATH.cur = None
            if path == "/workbook/map":                                       # R03-11 W9: explicit mapping of a relocated template-1 copy
                from v9.delta import mapping_view as _mv
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _mv.v_map(d, lang, tkr, q, csrf=self.server.csrf))
                finally:
                    _desk.LANG_PATH.cur = None
            if path == "/thesis/context":                                     # R03-15 S4: a citation bound to typed source context (draft)
                from v9.delta import context_view as _cx
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _cx.v_context(d, lang, tkr, q, self.server.csrf))
                except DeltaRefusal as exc:
                    return self._refused(exc, lang, "thesis")
                finally:
                    _desk.LANG_PATH.cur = None
            if path in ("/thesis/evidence", "/thesis/evidence.json"):         # R03-12 W7/W12: what the answer rests on (reads only)
                from v9.delta import evidence_view as _ev
                if path.endswith(".json"):
                    return self._bytes(_ev.export(d, q, tkr), "application/json", f"{re.sub(r'[^A-Za-z0-9_-]', '_', q.get('tid', ['thesis'])[0])}_source_ledger.json")
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _ev.v_evidence(d, lang, tkr, q))
                finally:
                    _desk.LANG_PATH.cur = None
            if path in ("/thesis/brief", "/thesis/brief.json"):               # R03-11 W7: deterministic research brief and review packet
                from v9.delta import brief_view as _bfv
                if path.endswith(".json"):
                    return self._bytes(_bfv.export(d, q, tkr), "application/json", f"{re.sub(r'[^A-Za-z0-9_-]', '_', q.get('tid', ['thesis'])[0])}_research_brief.json")
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _bfv.v_brief(d, lang, tkr, q))
                finally:
                    _desk.LANG_PATH.cur = None
            if path in ("/review/board", "/review/board.json"):               # R03-11 W6: pinned comparison board
                from v9.delta import board_view as _bdv
                if path.endswith(".json"):
                    return self._bytes(_bdv.export(d, q), "application/json", f"{re.sub(r'[^A-Za-z0-9_-]', '_', q.get('id', ['board'])[0])}_board.json")
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _bdv.v_board(d, lang, q, csrf=self.server.csrf))
                finally:
                    _desk.LANG_PATH.cur = None
            if path == "/review/binding":                                     # R03-11 W5: proposals, dry runs, report inspection
                from v9.delta import binding_view as _bv
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _bv.v_binding(d, lang, q, csrf=self.server.csrf))
                finally:
                    _desk.LANG_PATH.cur = None
            if path in ("/thesis/priority", "/thesis/priority.json"):         # R03-11 W4: evidence priority (read-only analysis; save is POST)
                from v9.delta import priority_view as _pv
                if path.endswith(".json"):
                    return self._bytes(_pv.export(d, lang, tkr, q), "application/json", f"{re.sub(r'[^A-Za-z0-9_-]', '_', q.get('tid', q.get('id', ['thesis']))[0])}_evidence_priority.json")
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _pv.v_priority(d, lang, tkr, q, csrf=self.server.csrf))
                finally:
                    _desk.LANG_PATH.cur = None
            if path in ("/thesis/trace", "/thesis/trace.json"):               # R03-11 W3: read-only cash-use trace (and its fictional fixture)
                from v9.delta import trace_view as _tv3
                if path == "/thesis/trace" and q.get("fixture"):
                    _desk.LANG_PATH.cur = path
                    try:
                        return self._send(200, _tv3.v_fixture(lang, q))
                    finally:
                        _desk.LANG_PATH.cur = None
                if path.endswith(".json"):
                    tid_ = re.sub(r"[^A-Za-z0-9_-]", "_", q.get("tid", ["thesis"])[0])
                    return self._bytes(_tv3.export(d, lang, tkr, q), "application/json", f"{tid_}_cash_trace.json")
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _tv3.v_trace(d, lang, tkr, q))
                finally:
                    _desk.LANG_PATH.cur = None
            if path == "/question/inverse":                                     # R03-37 W02: the exact one-input search for a saved question (calculates only)
                from v9.delta import qinverse_view as _qi
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _qi.v_inverse(d, lang, q, csrf=self.server.csrf))
                finally:
                    _desk.LANG_PATH.cur = None
            if path == "/question" and q.get("pv"):                            # R03-52 xj (R0352-XJ-QPRG-01): a stored preview by its opaque id
                from v9.delta import question_view as _qv, qpreview as _qp
                rec = _qp.store_for(self.server).get(q["pv"][0], root=d.root)
                if rec["state"] not in (_qp.OPEN, _qp.SAVED):
                    return self._send(410, _qp.gone_page(lang, rec))
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _qv.v_question_preview(d, lang, q["pv"][0], rec, csrf=self.server.csrf))
                finally:
                    _desk.LANG_PATH.cur = None
            if path in ("/question", "/question/rebase"):                     # R03-11 W2: the guided question editor
                from v9.delta import question_view as _qv
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, (_qv.v_rebase if path.endswith("rebase") else _qv.v_question)(d, lang, q, csrf=self.server.csrf))
                finally:
                    _desk.LANG_PATH.cur = None
            if path in ("/review/correction", "/review/correction.json"):      # R03-11 W1: correction proposals (read-only here)
                from v9.delta import correction_view as _cv
                if path.endswith(".json"):
                    return self._bytes(_cv.export(d, q), "application/json", f"{re.sub(r'[^A-Za-z0-9_-]', '_', q.get('id', ['correction'])[0])}_correction_proposal.json")
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _cv.v_correction(d, lang, q, csrf=self.server.csrf))
                finally:
                    _desk.LANG_PATH.cur = None
            if path in ("/review/versions", "/review/versions.json"):          # R03-10 T3: what changed and why (writes nothing)
                from v9.delta import review_view as _rv
                if path.endswith(".json"):
                    return self._bytes(_rv.versions_json(d, q), "application/json", f"{re.sub(r'[^A-Za-z0-9_-]', '_', q.get('tid', ['scenarios'])[0])}_version_comparison.json")
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _rv.v_versions(d, lang, q))
                finally:
                    _desk.LANG_PATH.cur = None
            if path in ("/review/scenario", "/review/scenario.json", "/review/scenarios"):     # R03-10 T2: saved draft scenarios
                from v9.delta import review_view as _rv
                if path.endswith(".json"):
                    sid_ = re.sub(r"[^A-Za-z0-9_-]", "_", q.get("id", ["scenario"])[0])
                    return self._bytes(_rv.scenario_json(d, q), "application/json", f"{sid_}_r{re.sub(r'[^0-9]', '', q.get('rev', [''])[0]) or 'latest'}_draft_scenario.json")
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _rv.v_scenario(d, lang, q, csrf=self.server.csrf) if path == "/review/scenario" else _rv.v_scenarios(d, lang, q))
                finally:
                    _desk.LANG_PATH.cur = None
            if path in ("/review/compare", "/review/compare.json"):            # R03-9 rev2: draft comparison of recorded readings (GET; writes nothing)
                from v9.delta import review_view as _rv
                if path.endswith(".json"):
                    tid_ = re.sub(r"[^A-Za-z0-9_-]", "_", q.get("tid", ["thesis"])[0])
                    return self._bytes(_rv.compare_json(d, q), "application/json", f"{tid_}_draft_comparison.json")
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _rv.v_compare(d, lang, q, store=self.server.store, csrf=self.server.csrf))
                finally:
                    _desk.LANG_PATH.cur = None
            if path in ("/review/workspace", "/review/workspace/packet"):
                from v9.delta import review_view as _rv
                if path.endswith("/packet"):
                    return self._bytes(_rv.packet(d), "application/json", "review_packet_critical_path.json")
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _rv.v_review(d, lang, q, csrf=self.server.csrf, store=self.server.store))
                finally:
                    _desk.LANG_PATH.cur = None
            if path == "/protection":                                                    # R03-31 W03: AI Protection / Protection IA (read-only)
                from v9.delta import protection_view as _pv
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _pv.v_protection(d, lang, q, store=self.server.store))      # R03-44 ya: recorded provider state from the workspace ledger (read only)
                finally:
                    _desk.LANG_PATH.cur = None
            if path == "/controls":
                from v9.delta import controls_view as _ctv
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _ctv.v_controls(d, lang, q))
                finally:
                    _desk.LANG_PATH.cur = None
            if path == "/inbox":
                from v9.delta import inbox_view as _iv
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _iv.v_inbox(d, lang, q, csrf=self.server.csrf))
                finally:
                    _desk.LANG_PATH.cur = None
            if path == "/notebook":
                from v9.delta import notebook_view as _nv
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _nv.v_notebook(d, lang, q, csrf=self.server.csrf))
                finally:
                    _desk.LANG_PATH.cur = None
            if path == "/stress":
                from v9.delta import stress_view as _sv
                _desk.LANG_PATH.cur = path
                try:
                    return self._send(200, _sv.v_fixture(d, lang, q))
                finally:
                    _desk.LANG_PATH.cur = None
            if path in ("/thesis", "/thesis/export", "/workbook", "/workbook/draft", "/workbook/copy", "/workbook/template"):
                from v9.delta import thesis_view as _tvc
                if not _tvc.theses_for(d, tkr):
                    d.company(tkr)                                   # unknown everywhere → the desk's own 404
            else:
                d.company(tkr)
            if path == "/thesis":
                from v9.delta import thesis_view as _tv
                return self._send(200, _tv.v_thesis(d, lang, tkr, q, csrf=self.server.csrf))
            if path == "/thesis/export":
                from v9.delta import thesis_view as _tv
                data, ctype, fn = _tv.export(d, lang, tkr, q)
                return self._bytes(data, ctype, fn)
            if path == "/workbook/template":
                from v9.delta import workbook_view as _wv
                data, ctype, fn = _wv.template_file(d, lang, tkr, q)
                return self._bytes(data, ctype, fn)
            if path in ("/workbook", "/workbook/draft", "/workbook/copy"):
                from v9.delta import workbook_view as _wv
                if path == "/workbook":
                    return self._send(200, _wv.v_workbook(d, lang, tkr, q, csrf=self.server.csrf))
                data, ctype, fn = (_wv.draft if path == "/workbook/draft" else _wv.copy_file)(d, lang, tkr, q)
                return self._bytes(data, ctype, fn)
            if path in ("/workspace", "/print", "/workspace/export", "/workspace/package"):
                _desk.require_scenario_versions(d, q)                          # R03-39 W06: before anything is reopened or calculated
            if path == "/company":
                return self._send(200, _desk.v_company(d, lang, tkr, q))
            if path == "/print":
                return self._send(200, _desk.v_print(d, lang, tkr, q))
            if path == "/workspace":
                return self._send(200, _desk.v_workspace(d, lang, tkr, q, csrf=self.server.csrf))
            if path == "/workspace/export":
                import contextlib as _cl
                from v9.delta import workspace as _w
                with (_w.exact_full() if _desk._scenario_exact_for(d, q) else _cl.nullcontext()):        # R03-34 W01: the export follows the scenario's contract
                    return self._workspace_export(d, lang, tkr, q)
            if path == "/workspace/package":                                   # R03-37 W01: one saved scenario, recomputable offline by its recipient
                from v9.delta import scenario_package as _sp
                sid, v = (q.get("sid", [""])[0] or ""), (q.get("v", [""])[0] or ""); data = _sp.build(d.case(tkr) or {}, d.store, sid, int(v) if v.isdecimal() else None)
                return self._bytes(data, "application/zip", f"{tkr}_{sid}_v{v or 'latest'}_scenario_package.zip")
            if path == "/changes":
                ids = sorted(r["proposal_id"] for r in self.server.store.records("ChangeProposal") if f":{tkr}:" in r["proposal_id"])
                props = [dict(prop.application_eligibility(self.server.store, i), state=prop.state(self.server.store, i)["state"]) for i in ids]
                return self._send(200, _desk.v_changes(d, lang, tkr, q, props))
            if path == "/exports":
                return self._send(200, _desk.v_exports(d, lang, tkr, q))
            if path == "/updates":
                return self._send(200, _desk.v_updates(d, lang, tkr, q))
            if path.startswith("/files/"):
                data, meta = d.file(tkr, urllib.parse.unquote(path[len("/files/"):]))
                ctype = {"md": "text/markdown; charset=utf-8", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "zip": "application/zip", "json": "application/json"}.get(meta.get("kind"), "application/octet-stream")
                return self._bytes(data, ctype, meta["name"])
        except DeltaRefusal as exc:
            _desk.LANG_PATH.cur = path                                          # R03-42 wj: a refusal page's language switch reopens the same request (reset by do_GET)
            if exc.code in ("SCENARIO_UNITS", "THESIS_UNITS"):                 # R03-36: plain words in the page's language
                return self._send(400, _desk.shell(lang, "YUCLAW", "desk", f'<p class="flash" role="alert" data-refusal="{exc.code}">{_desk.esc(_desk.units_text(exc, lang))}</p><p><a href="/desk?lang={lang}">{_desk.esc(_desk.t("desk", lang))}</a></p>'))
            if path in ("/workspace", "/workspace/package", "/workspace/export", "/print") and tkr and exc.code != "DESK" and _desk.record_not_found(exc):   # R0340-NA-01 (R03-41):
                L_ = "fr" if lang == "fr" else "en"         # a scenario page opened without a saved scenario, or from a stale link: the way back is this company's scenarios page
                if not d.case(tkr):                         # IR41-S1-03: a company without a scenario case has no scenarios page to choose or create on
                    return self._send(_refusal_status(exc), _desk.shell(lang, "YUCLAW", "desk", _desk.refusal_html(exc, lang, ("/desk", _desk.t("desk", lang)), action=_desk.SCENARIO_NO_CASE_ACTION[L_])))
                return self._send(_refusal_status(exc), _desk.shell(lang, "YUCLAW", "desk", _desk.refusal_html(exc, lang, ("/workspace", _desk.SCENARIO_PICK[L_], {"company": tkr}),
                                                                                                 action=_desk.SCENARIO_PICK_ACTION[L_] if path == "/workspace/package" else None)))
            back = ("/projects", _desk.t("projects", lang)) if path.startswith("/project") else ("/canada", _desk.t("canada", lang)) if path.startswith("/canada") else ("/desk", _desk.t("desk", lang))   # R03-42 wj (R0342-WJ-NA-04): the list the action names
            if tkr and (_desk.record_not_found(exc) or exc.code == _UNSUPPORTED):   # R03-42 wj (R0342-WJ-NA-02): a stale or later-build record keeps the company in the way back
                L_ = "fr" if lang == "fr" else "en"
                if path.startswith("/thesis"):
                    from v9.delta import thesis_view as _tvb
                    ids_ = _tvb.theses_for(d, tkr); tid_ = (q.get("tid", [""])[0] or "").strip()
                    if ids_:
                        back = ("/thesis", _desk.THESIS_BACK[L_], {"company": tkr, **({"tid": tid_} if tid_ in ids_ else {})})
                elif path in ("/workspace", "/workspace/package", "/workspace/export", "/print") and d.case(tkr):
                    back = ("/workspace", _desk.SCENARIO_PICK[L_], {"company": tkr})
            return self._send(_refusal_status(exc), _desk.shell(lang, "YUCLAW", "projects" if back[0] == "/projects" else "canada" if back[0] == "/canada" else "desk", _desk.refusal_html(exc, lang, back)))   # R03-39 W02/T7
        return self._not_found()

    def _workspace_export(self, d, lang, tkr, q):
        """/workspace/export body; runs inside the scenario's contract (R03-34 W01)."""
        from v9.delta import finbook, workspace as _w
        case = d.case(tkr)
        if case is None:
            raise DeltaRefusal("DESK", "no scenario case")                     # R03-37: an answer, not a dropped connection
        a = _desk.assumptions_from_query(case, q, lang); sid = (q.get("sid", [""])[0] or "")
        ver = (q.get("v", [""])[0] or ""); cv = (q.get("cv", [""])[0] or "")
        vn = lambda x: int(x) if x.isdecimal() else None                                                                    # noqa: E731
        if not a and sid:
            a = d.store.get(sid, vn(ver))["assumptions"]
        for x_, v_ in ((sid, ver), ((q.get("compare", [""])[0] or ""), cv)):     # R03-36: amounts saved in another unit are never exported in this one;
            if x_:                                                               # R03-38 W03: the version asked for (not only the latest) is checked
                _w.require_current(case, d.store.get(x_, vn(v_)))
        res = _w.run(case, a); cmp_sid = (q.get("compare", [""])[0] or ""); name = d.store.get(sid, vn(ver))["name"] if sid else "unsaved scenario"
        before = d.store.reopen(case, cmp_sid, int(cv) if cv.isdecimal() else None)["result"] if cmp_sid else _w.run(case, {})
        b = d.brief(tkr) or {}; changes = [{"item": _desk.L(c["item"], lang, False), "before": _desk.L(c.get("before"), lang, False), "after": _desk.L(c.get("after"), lang, False),
                                            "status": _desk.L(c.get("status"), lang, False), "basis": _desk.L(c.get("basis"), lang, False)} for c in b.get("model_changes", [])]
        sens = None; g = lambda k: (q.get(k, [""])[0] or "").strip()
        if g("sx") and g("sy") and g("sxv") and g("syv") and g("so"):
            sens = _w.sensitivity(case, a, (g("sx"), [v.strip() for v in g("sxv").split(",") if v.strip()][:8]), (g("sy"), [v.strip() for v in g("syv").split(",") if v.strip()][:8]), g("so"))
        four = None
        if case.get("attribution"):
            try:
                four = _w.four_cases(case, d.store.reopen(case, cmp_sid, int(cv) if cv.isdecimal() else None)["record"]["assumptions"] if cmp_sid else a)   # baseline = the compared scenario, never the display
            except DeltaRefusal:
                four = None
            cfg = case["attribution"]
            if sens is None and four is not None:                # default grid: put fraction x capex in the capex year -> closing cash in the put year
                cx = _D(four["assumptions"]["A"]["capex"][cfg["capex_period"]])
                sens = _w.sensitivity(case, four["assumptions"]["A"], (f"capex.{cfg['capex_period']}", [str(cx), str(cx + _D(cfg["capex_add"]))]),
                                      (f"issues.{cfg['put_issue']}.put_fraction", ["0", "0.5", "1"]), f"waterfall.{cfg['put_period']}.closing_usable_cash")
        ov = [_desk.L(x, lang, False) for x in b.get("conclusion", [])]                # workbook text (R03-43 xl: bytes as before)
        if res.get("precision") == _w.PRECISION_FULL:                    # R03-34 W01: which values are authoritative and what the spreadsheet recomputes
            sc_ = "scenario/3, converted scales" if res.get("dimensions") and lang != "fr" else "scenario/3, échelles converties" if res.get("dimensions") else "scenario/2"
            ov.append(f"Calcul : scénario exact ({sc_}). Unité : {case.get('unit')}. Les valeurs YUCLAW (colonne C) sont exactes : une fraction exacte ou une valeur de plus de 15 chiffres est écrite en texte exact. Les formules du tableur recalculent en virgule flottante binaire (environ 15 chiffres significatifs) ; elles aident à recalculer, elles ne décident pas."
                      if lang == "fr" else f"Calculation: exact scenario ({sc_}). Unit: {case.get('unit')}. YUCLAW values (column C) are exact: an exact fraction or a value longer than 15 digits is written as exact text. Spreadsheet formulas recompute in binary floating point (about 15 significant digits); they are a recomputation aid, not the decision.")
        data = finbook.financing_workbook(_w.effective_case(case, a), res, before=before, scenario_name=name, overview_lines=ov, proposed_changes=changes, sensitivity=sens, lang=lang, four=four)
        return self._bytes(data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"{tkr}_financing_workbook_{lang}.xlsx")

    def desk_post(self, path, form, lang):
        d = self.server.desk; tkr = (form.get("company") or "").strip().upper()
        try:
            d.company(tkr); case = d.case(tkr)
            if case is None:
                raise DeltaRefusal("DESK", "no scenario case")
            if form.get("sid"):                                                     # R03-39 W06: a later-version record is never versioned, migrated or duplicated here
                _desk.require_scenario_versions(d, {"sid": [form.get("sid")], "v": [form.get("v") or ""]})
            if path == "/workspace/save":
                raw = form.get("a") or "{}"
                if len(raw) > 16 * 1024:
                    raise DeltaRefusal("SCENARIO_STORE", "assumptions too large")
                import json as _json
                try:
                    a = _json.loads(raw)
                except ValueError:                                                         # R03-39 W02: the form's own text, told apart from a damaged stored file
                    raise DeltaRefusal("SCENARIO_INPUT", "assumptions are not valid JSON") from None
                if not isinstance(a, dict):
                    raise DeltaRefusal("SCENARIO_STORE", "assumptions must be an object")
                sid = form.get("sid") if form.get("mode") == "version" else None
                if sid and not form.get("base"):                                           # R0339-IR-08: a new version must say which saved version it started from (fail closed)
                    raise DeltaRefusal("SCENARIO_BASE_MISSING", "this save does not say which saved version it started from; open the latest version and save again from there; nothing was saved")
                contract = "exact" if form.get("contract") == "exact" else None            # R03-34 W01: an explicit migration of a recorded scenario/1 to scenario/2
                if form.get("mode") == "migrate":                                          # R03-37 W01: the previewed conversion of a saved scenario
                    r = d.store.migrate(case, form.get("sid", ""), int(form["v"]) if str(form.get("v", "")).isdecimal() else None, form.get("token", ""), form.get("mu") or None)
                else:
                    r = d.store.save(case, form.get("name", ""), a, scenario_id=sid, contract=contract, expect_latest=(form.get("base") or None) if sid else None,
                                     stale_code="SCENARIO_NEWER_SAVED")                 # R03-39: a second tab never saves over a version it did not see
            else:
                r = d.store.duplicate(case, form.get("sid", ""), form.get("name", ""))
            return self._redirect(f"/workspace?" + urllib.parse.urlencode({"company": tkr, "sid": r["scenario_id"], "lang": lang}))
        except (DeltaRefusal, ValueError) as exc:
            if _stored_fault(exc, form):                                       # R03-39 W02: a damaged stored file is not the user's input
                raise
            q = {"company": [tkr]}
            if form.get("sid"):
                q["sid"] = [form["sid"]]
            try:                                                               # R03-52 xk (XK-FN102-SAVE-01): the refused page keeps the inputs that were sent
                a_ = json.loads(form.get("a") or "{}") if len(form.get("a") or "") <= 16 * 1024 else {}
                c_ = d.case(tkr) if isinstance(a_, dict) and a_ else None
                if c_:
                    q.update({k: [v] for k, v in _desk.query_from_assumptions(c_, a_).items()})
            except (ValueError, TypeError, KeyError, AttributeError, DeltaRefusal):
                pass                                                           # unreadable inputs: the calculator opens blank, as before
            try:
                flash = _desk.units_text(exc, lang) if getattr(exc, "code", "") == "SCENARIO_UNITS" else _desk.refusal_plain(exc, lang)        # R03-52 xj: no 'UNAVAILABLE:' label before the sentence   # R0339-IR-06: the cause is never dropped
                return self._send(409, _desk.v_workspace(d, lang, tkr, q, flash=flash, csrf=self.server.csrf))
            except DeltaRefusal:                                                # R03-39 W02: the page itself cannot be shown: the refusal alone, in the page's language
                return self._refused(exc, lang, "desk")

    # ------------------------------------------------------------ views
    @staticmethod
    def _scenario_assumptions(q, inputs):
        g = lambda k, d=None: (q.get(k, [d])[0] or d)
        a = {"option_exercised": g("option") == "1", "share_price": g("price") or None, "issues": {}}
        for ins in inputs["convertibles"]:
            k = ins["key"]; a["issues"][k] = {"put_fraction": g(f"{k}_put", "0"), "convert_fraction": g(f"{k}_conv", "0"), "share_settled_fraction": g(f"{k}_settle", "1")}
        return a

    def _sc_switch(self):
        """R03-52 xj (XJ-PRG-01): the legacy scenario page reached by a kept form switches language and exports by the form's id alone."""
        return {"fs": self._fs_id} if getattr(self, "_fs_id", None) else {}

    def v_scenario(self, lang, q, before, after, error):
        from v9.delta import scenario as _sc
        inputs = self.server.scenario_inputs; g = lambda k, d="": q.get(k, [d])[0]
        f = [f'{_desk.prg_open("/scenario", lang, csrf=self.server.csrf)}<table><tr><th></th><th>{esc(t("sc_put", lang))}</th><th>{esc(t("sc_conv", lang))}</th><th>{esc(t("sc_settle", lang))}</th></tr>']
        for ins in inputs["convertibles"]:
            k = ins["key"]
            put = f'<input name="{k}_put" value="{esc_exact(g(k + "_put", "0"))}" size="5" inputmode="decimal">' if ins.get("put_date") else "—"
            f.append(f'<tr><td>{esc(ins["label"][lang] if isinstance(ins.get("label"), dict) else k)}</td><td>{put}</td><td><input name="{k}_conv" value="{esc_exact(g(k + "_conv", "0"))}" size="5" inputmode="decimal"></td><td><input name="{k}_settle" value="{esc_exact(g(k + "_settle", "1"))}" size="5" inputmode="decimal"></td></tr>')
        f.append(f'</table><label><input type="checkbox" name="option" value="1" {"checked" if g("option") == "1" else ""}> {esc(t("sc_option", lang))}</label>'
                 f'<label>{esc(t("sc_price", lang))} <input name="price" value="{esc_exact(g("price"))}" size="7" inputmode="decimal"></label><button>{esc(t("sc_run", lang))}</button></form>')
        out = f"<h2>{esc(t('scenario', lang))}</h2><p class='banner'>{esc(t('sc_note', lang))}</p>" + "".join(f)
        if error:
            return out + f"<p class='flash'>{esc(t('refused', lang))}{_frtypo.colon(lang)} {esc(error)}</p>"
        fmt = (lambda x: brief_fr(_sc.as_text(x))) if lang == "fr" else (lambda x: _sc.as_text(x))
        rows = []
        labels = inputs.get("labels", {})
        lab = lambda key: (labels.get(key, {}).get(lang) or key) if isinstance(labels.get(key), dict) else key
        for y in sorted(set(before["cash_principal_by_year"]) | set(after["cash_principal_by_year"])):
            from decimal import Decimal as _D
            b, a_ = before["cash_principal_by_year"].get(y, _D(0)), after["cash_principal_by_year"].get(y, _D(0))
            rows.append((f"Cash principal {lab(y)} ($m)" if lang == "en" else f"Principal payé en numéraire {lab(y)} (M$)", fmt(b), fmt(a_), fmt(a_ - b)))
            rows.append((f"  per scenario share {lab(y)} ($)" if lang == "en" else f"  par action du scénario {lab(y)} ($)", fmt(before["per_share"].get(y, _D(0))), fmt(after["per_share"].get(y, _D(0))), ""))
        for key, en, fr_ in (("conversion_shares", "Conversion shares issued in the scenario (m)", "Actions de conversion émises dans le scénario (M)"), ("capped_call_offset", "Capped-call offset (m)", "Compensation du capped call (M)"),
                             ("pro_forma_shares_after_scenario", "Scenario share count (m)", "Nombre d’actions du scénario (M)")):
            rows.append((en if lang == "en" else fr_, fmt(before[key]), fmt(after[key]), fmt(after[key] - before[key])))
        rows.append(("Operating cash and capex" if lang == "en" else "Trésorerie d’exploitation et investissements", "UNKNOWN", "UNKNOWN", ""))
        out += (f"<table><tr><th></th><th>{esc(t('sc_default', lang))}</th><th>{esc(t('sc_scenario', lang))}</th><th>{esc(t('sc_change', lang))}</th></tr>" +
                "".join(f"<tr><td>{esc(r[0])}</td><td class='num'>{esc(r[1])}</td><td class='num'>{esc(r[2])}</td><td class='num'>{esc(r[3])}</td></tr>" for r in rows) + "</table>")
        basis = after["per_share_basis"] if lang == "en" or not inputs["share_baseline"].get("definition_fr") else (
            "divisé par le nombre d’actions du scénario = base construite (" + inputs["share_baseline"]["definition_fr"] + ") + actions de conversion du scénario − compensation du capped call")
        out += f"<p class='mut'>{esc(brief_fr(basis) if lang == 'fr' else basis)}</p>"
        qs = urllib.parse.urlencode(self._sc_switch() or {k: v[0] for k, v in q.items()})       # R03-52 xj: by the kept form's id when there is one
        out += f'<p><a href="/scenario/export?{esc(qs)}">{esc(t("sc_export", lang))}</a></p>'
        out += f"<details><summary>{esc(t('sc_sources', lang))}</summary><table>" + "".join(f"<tr><td>{esc(s_['what'])}</td><td class='num'>{esc(s_['value'])}</td><td>{esc(s_['status'])}</td><td><a href='{esc(safe_href(s_['url']))}' rel='noreferrer'>source</a></td></tr>" for s_ in inputs["sources"]) + "</table></details>"
        return out

    def download(self, name):
        """Serve only files the brief lists, from the brief directory itself (no paths, no traversal)."""
        name = urllib.parse.unquote(name)
        allowed = {d["name"]: d.get("kind", "") for d in self.server.brief["downloads"]}
        if name not in allowed or "/" in name or "\\" in name or name.startswith("."):
            return self._not_found()
        p = (self.server.brief_dir / name).resolve()
        if p.parent != self.server.brief_dir or not p.is_file():
            return self._not_found()
        data = p.read_bytes(); ctype = {"md": "text/markdown; charset=utf-8", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "zip": "application/zip"}.get(allowed[name], "application/octet-stream")
        self.send_response(200)
        for k, v in (("Content-Type", ctype), ("Content-Disposition", f'attachment; filename="{name}"'), ("X-Content-Type-Options", "nosniff"), ("Cache-Control", "no-store"), ("Content-Length", str(len(data)))):
            self.send_header(k, v)
        self.end_headers(); self.wfile.write(data)

    def _csrf(self):
        return f'<input type="hidden" name="csrf" value="{esc_exact(self.server.csrf)}">'

    def v_setup(self, lang):
        tasks = self.server.store.records("TaskSetup")
        if not tasks:
            return f"<p>{esc(t('none', lang))}</p>"
        rows = []
        for tk in tasks:
            rows.append(f"<h2>{esc(t('task', lang))}{_frtypo.colon(lang)} {esc(tk['task_id'])}</h2><table>"
                        f"<tr><th>{esc(t('issuers', lang))}</th><td>{esc(', '.join(tk['issuers']))}</td></tr>"
                        f"<tr><th>{esc(t('asof', lang))}</th><td>{esc(tk['as_of'])}</td></tr>"
                        f"<tr><th>{esc(t('mapping', lang))}</th><td>{esc(tk['model_mapping'])}</td></tr>"
                        f"<tr><th>{esc(t('rights', lang))}</th><td>{esc(', '.join(tk['source_rights_policy']))}</td></tr>"
                        f"<tr><th>{esc(t('storage', lang))}</th><td>{esc(tk['local_storage_policy']['root'])} · {esc(tk['local_storage_policy']['egress'])}</td></tr>"
                        f"<tr><th>{esc(t('providers', lang))}</th><td>{esc('; '.join(p['name'] + ' ' + p['model_version'] for p in tk['permitted_providers']) or t('none', lang))}</td></tr>"
                        f"<tr><th>{esc(t('budget', lang))}</th><td>USD {esc(tk['budget']['max_cost_usd'])} · ops {esc(tk['budget']['max_operations'])} · egress {esc(tk['budget']['max_egress_bytes'])} B</td></tr></table>")
        return "".join(rows)

    def v_review(self, lang, pid):
        st = self.server.store; props = st.records("ChangeProposal")
        lst = "".join(f'<tr><td><a href="/review?lang={lang}&p={urllib.parse.quote(p["proposal_id"])}">{esc(p["proposal_id"])}</a></td><td>{esc(prop.state(st, p["proposal_id"])["state"])}</td><td>{esc(p["baseline_revision_id"])}</td><td>{len(p["changes"])}</td></tr>' for p in props)
        out = f'<p><a href="/review/facts?lang={lang}">{esc(t("facts", lang))}</a> · <a href="/review/impact?lang={lang}">{esc(t("impact", lang))}</a></p>' + f"<h2>{esc(t('proposals', lang))}</h2><table><tr><th>id</th><th>{esc(t('state', lang))}</th><th>baseline</th><th>#</th></tr>{lst}</table>"
        if not pid:
            return out
        v = export.proposal_view(st, pid, lang); p = v["proposal"]
        if v["fictional"]:
            out += f'<p class="flash">{esc(t("fictional", lang))}</p>'
        out += f"<h2>{esc(pid)} · {esc(v['state']['state'])}</h2>"
        if v["state"]["staleness"]:
            out += "<p class='flash'>" + "<br>".join(esc(s) for s in v["state"]["staleness"]) + "</p>"
        e = p["effects"]["years"]
        out += f"<h3>{esc(t('why', lang))}</h3><table><tr><th>{esc(t('year', lang))}</th><th>{esc(t('before', lang))}</th><th>{esc(t('after', lang))}</th><th>{esc(t('delta', lang))}</th><th>%</th></tr>"
        for y in model.YEARS:
            c = e[y]["cash_per_diluted_share"]
            out += f"<tr><td>{y}</td><td>{esc(c['before'] or t('unknown', lang))}</td><td>{esc(c['after'] or t('unknown', lang))}</td><td>{esc(c['delta'] or t('unknown', lang))}</td><td>{esc((c.get('relative') or {}).get('value_percent'))}</td></tr>"
        out += "</table>"
        out += f"<h3>{esc(t('changed', lang))}</h3><table><tr><th>{esc(t('assumption', lang))}</th><th>{esc(t('before', lang))}</th><th>{esc(t('after', lang))}</th><th>{esc(t('status', lang))}</th></tr>"
        for c in p["changes"]:
            out += f"<tr><td>{esc(c['after']['slot'])}</td><td>{esc((c['before'] or {}).get('value', '—'))}</td><td>{esc(c['after']['value'] if c['after']['value'] is not None else t('unknown', lang))}</td><td>{esc(c['after']['epistemic'])}</td></tr>"
        out += "</table>"
        ce = p["counterevidence"]
        out += f"<h3>{esc(t('counter', lang))} · {esc(ce['support_assessment'])}</h3><table>" + "".join(f'<tr><td class="{esc(f["severity"])}">{esc(f["severity"])}</td><td>{esc(f["code"])}</td><td class="w">{esc(f["detail"])}</td></tr>' for f in ce["findings"] if f["severity"] != "INFO") + "</table>"
        out += f"<details><summary>{esc(t('reverse', lang))}</summary><ul>" + "".join(f"<li>{esc(w['assumption_id'])}: {esc(w['would_reverse'])}</li>" for w in ce["what_would_reverse"]) + "</ul></details>"
        out += f"<details><summary>{esc(t('unknown', lang))} ({len(p['unknowns'])})</summary><ul>" + "".join(f"<li>{esc(u)}</li>" for u in p["unknowns"]) + "</ul></details>"
        if v["state"]["state"] in ("REVIEW_REQUIRED",):
            out += (f'<form method="post" action="/review/decide?lang={lang}">{self._csrf()}<input type="hidden" name="proposal_id" value="{esc_exact(pid)}">'
                    f'<label><select name="decision"><option value="approve">{esc(t("approve", lang))}</option><option value="reject">{esc(t("reject", lang))}</option><option value="request_more_evidence">{esc(t("more", lang))}</option></select></label>'
                    f'<label>{esc(t("reason", lang))} <textarea name="reason" rows="3" cols="60" maxlength="2000"></textarea></label>'
                    f'<label>{esc(t("minutes", lang))} <input name="minutes" inputmode="decimal" maxlength="12"></label><button>{esc(t("submit", lang))}</button></form>')
        return out

    def v_impact(self, lang, source_id):
        from v9.delta import impact
        st = self.server.store; srcs = {}
        for s_ in st.records("Source"):
            srcs.setdefault(s_["source_id"], []).append(s_["version"])
        out = f"<h2>{esc(t('impact', lang))}</h2><table><tr><th>source</th><th>{esc(t('versions', lang))}</th></tr>"
        for sid, vs in sorted(srcs.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:200]:
            out += f'<tr><td><a href="/review/impact?lang={lang}&source={urllib.parse.quote(sid)}">{esc(sid)}</a></td><td>{esc(", ".join("v" + str(v) for v in vs))}</td></tr>'
        out += "</table>"
        if not source_id:
            return out
        r = impact.source_impact(st, source_id)
        out += f"<h3>{esc(source_id)}</h3><p class='mut'>{esc(t('guarantee', lang))}</p>"
        out += f"<h3>{esc(t('dep_facts', lang))} ({r['counts']['facts']})</h3><table>" + "".join(
            f"<tr><td>{esc(f['fact_id'])}</td><td>{esc(f['link'])}</td><td>{esc(f['period'])}</td><td>{esc(f['value'])} {esc(f['unit'])}</td><td>v{esc(f['source_version'])}</td><td>{esc(t('current', lang) if f['current'] else t('superseded', lang))}</td><td>{esc('; '.join(v['decision'] + ' (' + v['role'] + ')' for v in f['reviews']))}</td></tr>" for f in r["facts"]) + "</table>"
        out += f"<h3>{esc(t('dep_assumptions', lang))} ({r['counts']['assumptions']})</h3><table>" + "".join(
            f"<tr><td>{esc(a['revision_id'])}</td><td>{esc(a['slot'])}</td><td>{esc(a['value'])}</td><td>{esc(a['epistemic'])}</td></tr>" for a in r["assumptions"]) + "</table>"
        out += f"<h3>{esc(t('dep_rows', lang))}</h3>" + "".join(f"<p>{esc(m['revision_id'])}: {esc(', '.join(x['row'] for x in m['rows']))}</p>" for m in r["model_rows"])
        out += f"<h3>{esc(t('dep_props', lang))} ({r['counts']['proposals']})</h3><table><tr><th>id</th><th>{esc(t('dependency', lang))}</th><th>{esc(t('state', lang))}</th><th>{esc(t('action', lang))}</th></tr>" + "".join(
            f"<tr><td>{esc(x['proposal_id'])}</td><td>{esc(x['dependency'])}</td><td>{esc(x['state'])}</td><td class='w'>{esc(x['action'])}<br><span class='mut'>{esc('; '.join(x['staleness'] + x['notes']))}</span></td></tr>" for x in r["proposals"]) + "</table>"
        out += f"<h3>{esc(t('dep_exports', lang))} ({r['counts']['exports']})</h3><ul>" + "".join(f"<li>{esc(e['export_id'])}: {esc(e['status'])}</li>" for e in r["exports"]) + "</ul>"
        return out

    def v_facts(self, lang, entity, batch=False):
        from v9.delta import review as rv
        from v9.delta.contracts import ERROR_CODES, FACT_REVIEW_DECISIONS
        q = rv.queue(self.server.store, entity=entity, limit=100000)
        binfo = {}
        if self.server.batch:
            binfo = {b["fact_id"]: b for b in self.server.batch["items"]}
        items = rv.prioritize(q, interpretations={k: {"effect_usd_million": v.get("difference_between_readings_usd_million"), "competing": v.get("competing_interpretation")} for k, v in binfo.items()})
        if batch:
            items = [i for i in items if i["fact_id"] in binfo]
        items = items[:50]
        links = f'<a href="/review/facts?lang={lang}">{esc(t("all_items", lang))}</a>' + (f' · <a href="/review/facts?lang={lang}&batch=1">{esc(t("batch", lang))} ({len(binfo)})</a>' if binfo else "")
        out = f"<h2>{esc(t('facts', lang))} ({q['count']}) · {'étiquettes du propriétaire' if lang == 'fr' else 'owner labels'}{_frtypo.colon(lang)} {q['owner_labels_recorded']}</h2><p>{links}</p><p class='mut'>{esc(_FACTS_INSTR_FR if lang == 'fr' else q['instructions'])} {esc(t('order_note', lang))}</p>"
        if not items:
            return out + f"<p>{esc(t('nofacts', lang))}</p>"
        for it in items:
            b = binfo.get(it["fact_id"])
            extra = (f"<p><b>{esc(t('proposed_reading', lang))}{_frtypo.colon(lang)}</b> {esc(b['proposed_reading'])}<br><b>{esc(t('competing', lang))}{_frtypo.colon(lang)}</b> {esc(b['competing_interpretation'])}<br>"
                     f"<b>{esc(t('affected', lang))}{_frtypo.colon(lang)}</b> {esc(b['affected_model_result'])}</p>") if b else ""
            out += (f"<details><summary>{esc(it['entity'])} · {esc(it['metric'])} · {esc(it['period']['label'])} · {esc(t('proposed', lang))}{_frtypo.colon(lang)} {esc(it['proposed_value'] if it['proposed_value'] is not None else t('unknown', lang))} {esc(it['unit'])}</summary>"
                    f"<p><b>{esc(t('passage', lang))}{_frtypo.colon(lang)}</b> “{esc(it['passage'] or it['locator'].get('table_cell'))}”<br><span class='mut'>{esc(it['source']['url'])} · {esc(it['source']['accession'])}</span></p>"
                    + extra + f"<p><b>{esc(t('uncert', lang))}{_frtypo.colon(lang)}</b></p><ul>" + "".join(f"<li>{esc(u)}</li>" for u in it["uncertainty"]) + "</ul>"
                    f'<form method="post" action="/review/fact?lang={lang}">{self._csrf()}<input type="hidden" name="fact_id" value="{esc_exact(it["fact_id"])}"><input type="hidden" name="entity" value="{esc_exact(entity or "")}">'
                    f'<label>{esc(t("decision_f", lang))} <select name="decision" required><option value="">—</option>' + "".join(f'<option>{d}</option>' for d in FACT_REVIEW_DECISIONS) + "</select></label>"
                    f'<label>{esc(t("corrected", lang))} <input name="corrected" inputmode="decimal" maxlength="40"></label>'
                    f'<label>{esc(t("errclass", lang))} <select name="error_class"><option value="">—</option>' + "".join(f'<option>{c}</option>' for c in ERROR_CODES) + "</select></label>"
                    f'<label>{esc(t("reason", lang))} <textarea name="reason" rows="2" cols="60" maxlength="2000"></textarea></label>'
                    f'<label>{esc(t("minutes", lang))} <input name="minutes" inputmode="decimal" maxlength="12"></label><button>{esc(t("submit", lang))}</button></form></details>')
        return out

    def v_export(self, lang):
        st = self.server.store
        out = f"<h2>{esc(t('exports', lang))}</h2><table><tr><th>proposal</th><th>packet</th><th>sha256</th><th>xlsx</th></tr>"
        out += "".join(f"<tr><td>{esc(e['proposal_id'])}</td><td>{esc(e['packet_path'])}</td><td>{esc(e['packet_sha256'][:16])}…</td><td>{esc(e['xlsx_path'])}</td></tr>" for e in st.records("ExportRecord")) + "</table>"
        for p in st.records("ChangeProposal"):
            out += (f'<form method="post" action="/export/build?lang={lang}">{self._csrf()}<input type="hidden" name="proposal_id" value="{esc_exact(p["proposal_id"])}">'
                    f'<button>{esc(t("build", lang))} · {esc(p["proposal_id"])}</button></form>')
        out += f"<h3>{esc(t('limits', lang))}</h3><ul>" + "".join(f"<li>{esc(x)}</li>" for x in export.limits_display(lang)) + "</ul>"
        out += f"<p class='mut'>{esc(t('verify', lang))}{_frtypo.colon(lang)} <code>python3 -m v9.delta verify PACKET.zip</code></p>"
        return out


UNEXPECTED = {"en": ("Something went wrong while preparing this answer", "No detail is shown here or written to the server log, because it could contain private folder names or document text. Check that the workspace files are present and readable, then try again."),
              "fr": ("Un problème est survenu pendant la préparation de cette réponse", "Aucun détail n’est affiché ici ni écrit dans le journal du serveur, car il pourrait contenir des noms de dossiers privés ou du texte de document. Vérifiez que les fichiers de l’espace sont présents et lisibles, puis réessayez.")}

# ---------------------------------------------------------------- R03-39 W02: expected failures reading stored data (a typed page, not the generic 500)
_refusal_status = _desk.refusal_status


def _fault_code(exc) -> str | None:
    """The stable code of an expected stored-data failure, or None (a genuinely unexpected internal error)."""
    import zipfile
    if isinstance(exc, UnicodeDecodeError):
        return "RECORD_ENCODING"
    if isinstance(exc, (json.JSONDecodeError, zipfile.BadZipFile)):
        return "RECORD_MALFORMED"
    if isinstance(exc, PermissionError):
        return "RECORD_ACCESS_DENIED"
    if isinstance(exc, (FileNotFoundError, NotADirectoryError)):
        return "RECORD_MISSING"
    if isinstance(exc, IsADirectoryError):
        return "RECORD_MALFORMED"
    return None


def _post_page(path: str):
    """R03-43 xe (R0343-XE-LANG-01): the GET page a /project form posts from (/project/funding/save -> /project/funding). A refused POST
    re-renders that page; its language switch must reopen it (with the kept entries, as on the GET page) instead of the project list.
    None when no such page exists (the switch then keeps its section default)."""
    from v9.delta import desk as _d
    p = _POST_PAGES.get(path) or path.rsplit("/", 1)[0]
    return p if p in _d.ROUTES_GET else None


_POST_PAGES = {"/projects/create": "/projects", "/projects/template/import": "/projects", "/projects/template/save": "/project", "/project/member/add": "/project", "/project/member/remove": "/project",
               "/project/action": "/project", "/project/obs/add": "/project/doc", "/project/obs/remove": "/project/sources", "/project/recon/save": "/project/recon", "/project/bridge/save": "/project/bridge",
               "/project/calendar/new": "/project/calendar", "/project/calendar/save": "/project/calendar", "/project/explore/run": "/project/explore", "/project/explore/open": "/project/explore",
               "/project/plan/add": "/project/plan", "/project/plan/edit": "/project/plan", "/project/plan/evaluate": "/project/plan", "/project/batch/add": "/project/batch", "/project/batch/save": "/project/batch",
               "/project/conflicts/explain": "/project/conflicts", "/project/workbook/export": "/project/workbook", "/project/workbook/save": "/project/workbook", "/project/checkpoint/save": "/project/checkpoints",
               "/project/fork": "/project/checkpoint", "/project/funding/witness/save": "/project/funding/recovery", "/project/funding/brief/save": "/project/funding", "/project/funding/migrate": "/project/funding",
               "/project/funding/rules/preview": "/project/funding", "/project/funding/rules/save": "/project/funding"}


def _stored_fault(exc, form) -> bool:
    """A ValueError/OSError caught by a POST handler that comes from a stored file, not from the submitted form: form text is decoded with
    replacement (never a UnicodeDecodeError), and a JSON error on the form's own text carries that text as its document."""
    if isinstance(exc, (UnicodeDecodeError, OSError)):
        return True
    if isinstance(exc, json.JSONDecodeError):
        if not (exc.doc or "").strip():                                   # R0339-IR-05: an empty document is a stored file emptied by an interrupted write (form JSON is parsed
            return True                                                     # only at /workspace/save, which reads an empty field as "{}" and types its own errors)
        vals = [v for v in (form or {}).values() if isinstance(v, str) and v]
        return not any(v == exc.doc or v.startswith(exc.doc) for v in vals)
    return False


FORM_BACK = {"en": "Back to the form (your earlier entries are not kept)", "fr": "Revenir au formulaire (vos saisies précédentes ne sont pas conservées)"}     # R03-42 wj (R0342-WJ-NA-04)
FORM_EXPIRED = {                                                                # R03-42 wj (R0342-WJ-ERR-02)
    "en": {"h": "This form is out of date", "what": "The form you sent was opened before YUCLAW was last started (or it did not come from this YUCLAW window), so it was not accepted.",
           "saved": "No. Nothing was read from the form and nothing was saved.", "next": "Open the page again with the link below (or reload it), fill in the form again if needed, and send it again.",
           "back": "Open the page again"},
    "fr": {"h": "Ce formulaire n’est plus à jour", "what": "Le formulaire envoyé a été ouvert avant le dernier démarrage de YUCLAW (ou il ne vient pas de cette fenêtre YUCLAW)\u00a0; il n’a donc pas été accepté.",
           "saved": "Non. Rien n’a été lu dans le formulaire et rien n’a été enregistré.", "next": "Rouvrez la page avec le lien ci-dessous (ou rechargez-la), remplissez de nouveau le formulaire au besoin, puis renvoyez-le.",
           "back": "Rouvrir la page"}}
READ = {"h": {"en": "This page could not be opened", "fr": "Cette page n’a pas pu être ouverte"},
        "what": {"en": "What could not be opened", "fr": "Ce qui n’a pas pu être ouvert"},
        "file": {"en": "File in this workspace", "fr": "Fichier de cet espace"},
        "saved": {"en": "Was anything saved?", "fr": "Quelque chose a-t-il été enregistré ?"},
        "next": {"en": "What you can do", "fr": "Que faire"},
        "get": {"en": "No. Nothing was saved or changed: this page only reads.", "fr": "Non. Rien n’a été enregistré ni modifié : cette page ne fait que lire."},
        "post_none": {"en": "No. Nothing was saved: the workspace files are as they were before this request.", "fr": "Non. Rien n’a été enregistré : les fichiers de l’espace sont tels qu’avant cette demande."},
        "post_some": {"en": "Possibly: {n} file(s) of the workspace changed while this request ran. Nothing is reported as saved; open the list of saved records and check before trying again.",
                      "fr": "Peut-être : {n} fichier(s) de l’espace ont changé pendant cette demande. Rien n’est annoncé comme enregistré ; ouvrez la liste des enregistrements et vérifiez avant de réessayer."},
        "post_unread": {"en": "This could not be confirmed (the workspace could not be read to compare). Nothing is reported as saved; check the list of saved records before trying again.",
                        "fr": "Cela n’a pas pu être confirmé (l’espace de travail n’a pas pu être lu pour comparer). Rien n’est signalé comme enregistré ; vérifiez la liste des éléments enregistrés avant de réessayer."},
        "post_unknown": {"en": "This could not be confirmed (the workspace is too large to compare). Nothing is reported as saved; check the list of saved records before trying again.",
                         "fr": "Impossible de le confirmer (l’espace est trop grand pour être comparé). Rien n’est annoncé comme enregistré ; vérifiez la liste des enregistrements avant de réessayer."},
        "HISTORY_MARKER_MISSING": {"en": "A small file of the research history this page needs is missing (review/research.head.json or review/research.identity.json). The history file was not changed and was not read as complete. Restore the whole review folder from your backup, or start a new history after confirming on the restart page.",
                                   "fr": "Un petit fichier de l’historique de recherche dont cette page a besoin est absent (review/research.head.json ou review/research.identity.json). Le fichier d’historique n’a pas été modifié ni lu comme complet. Restaurez tout le dossier review depuis votre sauvegarde, ou commencez un nouvel historique après confirmation sur la page de reprise."},   # R03-52 xr
        "HISTORY_OTHER_WORKSPACE": {"en": "The research history this page needs holds records saved in another workspace. It was not read as this workspace's history and was not changed. Put back this workspace's own review folder from your backup, then open this page again.",
                                    "fr": "L’historique de recherche dont cette page a besoin contient des enregistrements faits dans un autre espace de travail. Il n’a pas été lu comme l’historique de cet espace et n’a pas été modifié. Remettez le dossier review de cet espace depuis votre sauvegarde, puis rouvrez cette page."},   # R03-52 xr
        "JOURNAL_DAMAGED": {"en": "A saved history this page needs has a damaged line. It was not changed or repaired, and no line was skipped. Keep a copy of it as it is, restore it from your backup, then open this page again.",
                            "fr": "Un historique enregistré dont cette page a besoin contient une ligne endommagée. Il n’a été ni modifié ni réparé, et aucune ligne n’a été ignorée. Gardez-en une copie telle quelle, restaurez-le depuis votre sauvegarde, puis rouvrez cette page."},
        "RECORD_MISSING": {"en": "A file this page needs is not there. It may have been moved, renamed or deleted. Put it back (for example from your backup), then open this page again. Nothing was created in its place.",
                           "fr": "Un fichier dont cette page a besoin est absent. Il a peut-être été déplacé, renommé ou supprimé. Remettez-le en place (par exemple depuis votre sauvegarde), puis rouvrez cette page. Rien n’a été créé à sa place."},
        "RECORD_ACCESS_DENIED": {"en": "A file this page needs cannot be read with your account’s permissions. Make it readable for the account that runs YUCLAW, then open this page again. The file was not changed.",
                                 "fr": "Un fichier dont cette page a besoin ne peut pas être lu avec les droits de votre compte. Rendez-le lisible pour le compte qui exécute YUCLAW, puis rouvrez cette page. Le fichier n’a pas été modifié."},
        "RECORD_ENCODING": {"en": "A file this page needs contains bytes that are not valid UTF-8 text, so it may be damaged. It was not changed or repaired. Keep a copy of it as it is, restore it from your backup, then open this page again.",
                            "fr": "Un fichier dont cette page a besoin contient des octets qui ne sont pas du texte UTF-8 valide ; il est peut-être endommagé. Il n’a été ni modifié ni réparé. Gardez-en une copie telle quelle, restaurez-le depuis votre sauvegarde, puis rouvrez cette page."},
        "RECORD_MALFORMED": {"en": "A file this page needs is not valid JSON (or not a valid archive), so it may be damaged or have been edited by hand. It was not changed or repaired. Keep a copy of it as it is, restore it from your backup, then open this page again.",
                             "fr": "Un fichier dont cette page a besoin n’est pas un JSON (ou une archive) valide ; il est peut-être endommagé ou a été modifié à la main. Il n’a été ni modifié ni réparé. Gardez-en une copie telle quelle, restaurez-le depuis votre sauvegarde, puis rouvrez cette page."},
        "code": {"en": "Diagnostic code", "fr": "Code de diagnostic"}}
OPS = (("/files/", "a file listed for this company", "un fichier listé pour cette société"),
       ("/source", "the archived source document at its stored passage", "le document source archivé, au passage enregistré"),
       ("/workspace", "this company’s case and saved scenarios", "le dossier et les scénarios enregistrés de cette société"), ("/print", "this company’s case and saved scenarios", "le dossier et les scénarios enregistrés de cette société"),
       ("/review/scenario", "the saved draft scenarios", "les scénarios brouillons enregistrés"), ("/company", "this company’s brief and case", "la note et le dossier de cette société"),
       ("/thesis", "the saved questions", "les questions enregistrées"), ("/question", "the saved questions", "les questions enregistrées"),
       ("/project/received", "the received package", "le dossier reçu"), ("/project/wbfund", "the returned workbook and its project", "le classeur retourné et son projet"),
       ("/project/workbook", "the returned workbook and its project", "le classeur retourné et son projet"), ("/project/content", "the content decisions of this project", "les décisions sur les textes de ce projet"),
       ("/project/revisions", "the source revisions of this project", "les révisions de source de ce projet"), ("/project/funding", "the funding plans of this project", "les plans de financement de ce projet"),
       ("/project/package", "this project’s package", "le dossier de ce projet"), ("/projects", "the saved projects", "les projets enregistrés"),
       ("/project", "this project’s saved records", "les enregistrements de ce projet"), ("/canada", "the company catalog", "le catalogue des sociétés"), ("/review", "the saved review records", "les enregistrements de revue"))
FILE_KIND = (("review/", "research journal", "journal de recherche"), ("scenarios/", "scenario journal", "journal des scénarios"), ("theses/", "saved-question journal", "journal des questions"),
             ("c/", "company files", "fichiers de la société"), ("canada/", "company catalog", "catalogue des sociétés"), ("packages/", "received packages folder", "dossier des envois reçus"),
             ("workbooks/", "workbook folder", "dossier des classeurs"))


def _operation(route, lang) -> str:
    for pre, en, fr in OPS:
        if route.startswith(pre) and (pre.endswith("/") or route[len(pre):][:1] in ("", "/", ".", "s")):
            return fr if lang == "fr" else en
    return "les enregistrements que cette page lit" if lang == "fr" else "the records this page reads"


def _file_label(exc, desk_root, lang) -> str | None:
    """A failing file named relative to the workspace (never an absolute path); None when the error carries no file under it."""
    import pathlib
    fn = getattr(exc, "filename", None)
    if not fn or desk_root is None:
        return None
    try:
        p = pathlib.Path(fn).resolve(); ws = desk_root.parent
        rel = p.relative_to(desk_root).as_posix() if desk_root in p.parents else (p.relative_to(ws).as_posix() if ws in p.parents else None)
    except (OSError, ValueError):
        return None
    if rel is None:
        return None
    kind = next(((fr if lang == "fr" else en) for pre, en, fr in FILE_KIND if rel.startswith(pre)), "documents sources archivés" if lang == "fr" and rel.startswith("v10/") else "archived source documents" if rel.startswith("v10/") else None)
    rel = rel if len(rel) <= 120 else rel[:117] + "…"
    return f"{kind} — {rel}" if kind else rel


def _snapshot(server, limit=20000):
    """Size and modification time of every workspace file (lock files and hidden folders excluded), to say after a failed write whether
    anything changed. None when the workspace is too large to compare."""
    import os
    roots = [r for r in (getattr(getattr(server, "desk", None), "root", None), getattr(getattr(server, "store", None), "root", None)) if r is not None]
    out = {}
    for root in roots:
        for dp, dn, fns in os.walk(root):
            dn[:] = [x for x in dn if not x.startswith(".")]
            for f in fns:
                if f.startswith("."):
                    continue
                pth = os.path.join(dp, f)
                try:
                    st = os.stat(pth)
                except OSError:
                    continue
                out[pth] = (st.st_size, st.st_mtime_ns)
                if len(out) > limit:
                    return None
    return out


def _stored_data_refusal(body: bytes, code: int) -> bool:
    """A refusal page about stored data: any 5xx refusal, or a refusal whose code is a stored-data failure (READ_FAILURES, e.g. HISTORY_MISSING 404)."""
    from v9.delta.contracts import READ_FAILURES
    m = re.search(rb'data-refusal="([A-Z0-9_]+)"', body)
    return bool(m) and (code >= 500 or m.group(1).decode() in READ_FAILURES or b"data-stored-failure=" in body)     # R03-42 wj: a missing stored case file (404)


def _with_saved_line(handler, body: bytes) -> bytes:
    """R03-40 lead (journey finding): a stored-data refusal page built by a view that caught the refusal itself (e.g. HISTORY_MISSING on /projects) had no
    'Was anything saved?' line, unlike the pages answered by _guarded. Insert the same measured line after the first refusal element: a GET only
    reads; a POST compares the workspace snapshot taken before the request (never a bare claim). Pages without a refusal element are unchanged."""
    i = body.find(b"data-refusal=")
    j = body.find(b"</p>", i) if i >= 0 else -1
    if j < 0:
        return body
    L = "fr" if b'lang="fr"' in body[:600] else "en"
    line = f'<p data-saved><b>{esc(READ["saved"][L])}</b> {esc(_saved_text(handler, getattr(handler, "_before", None), L))}</p>'.encode("utf-8")
    return body[:j + 4] + line + body[j + 4:]


def _saved_text(handler, before, L) -> str:
    """Whether anything was saved: a GET only reads; a POST compares the workspace before and after (never a bare claim)."""
    if handler.command == "GET":
        return READ["get"][L]
    after = _snapshot(handler.server) if before is not None else None
    if before is None or after is None:
        return READ["post_unknown"][L]
    n = sum(1 for k in set(before) | set(after) if before.get(k) != after.get(k))
    return READ["post_none"][L] if n == 0 else READ["post_some"][L].format(n=n)


def _read_failure_body(handler, code, exc, lang, route, before) -> bytes:
    L = "fr" if lang == "fr" else "en"; d = getattr(handler.server, "desk", None)
    saved = _saved_text(handler, before, L)
    fl = _file_label(exc, getattr(d, "root", None), L)
    back = ("/projects", _desk.t("projects", L)) if route.startswith("/project") else ("/canada", _desk.t("canada", L)) if route.startswith("/canada") else ("/desk", _desk.t("desk", L))
    c = "\u00a0:" if L == "fr" else ":"                                              # French: a no-break space before the colon
    body = (f'<section role="alert" data-refusal="{code}" aria-labelledby="h-rf"><h2 id="h-rf">{esc(READ["h"][L])}</h2>'
            f'<p><b>{esc(READ["what"][L])}{c}</b> {esc(_operation(route, L))}' + (f'<br><b>{esc(READ["file"][L])}{c}</b> <code>{esc(fl)}</code>' if fl else "") + "</p>"
            f'<p><b>{esc(READ["saved"][L])}</b> {esc(saved)}</p><p><b>{esc(READ["next"][L])}{c}</b> {esc(READ[code][L])}</p>'
            f'<p class="mut">{esc(READ["code"][L])}{c} <code>{code}</code></p></section><p><a href="{esc(back[0])}?lang={L}">{esc(back[1])}</a></p>')
    try:
        return _desk.shell(L, READ["h"][L], "projects" if back[0] == "/projects" else "canada" if back[0] == "/canada" else "desk", body)
    except Exception:                                                            # noqa: BLE001 -- the plain page below needs nothing from the workspace
        return f'<!doctype html><html lang="{L}"><head><meta charset="utf-8"><title>{esc(READ["h"][L])}</title></head><body>{body}</body></html>'.encode("utf-8")


def _write_page(handler, status, body):
    try:
        handler._send(status, body)                                              # the preparation banner too, when the workspace is marked
    except (BrokenPipeError, ConnectionResetError):
        pass
    except Exception:                                                            # noqa: BLE001 -- the banner reads a workspace file that may be the cause
        try:
            handler.send_response(status)
            for k, v in (("Content-Type", "text/html; charset=utf-8"), ("Content-Security-Policy", CSP), ("X-Content-Type-Options", "nosniff"), ("Cache-Control", "no-store"), ("Content-Length", str(len(body)))):
                handler.send_header(k, v)
            handler.end_headers(); handler.wfile.write(body)
        except Exception:                                                        # noqa: BLE001 -- the answer may already be under way
            pass


def _guarded(fn):
    """R03-38 W10: an unexpected error answers a plain 500 page instead of dropping the connection, and neither the page nor the server's
    log line carries the error text or the request's query (either may hold a local path or customer text). Applied to do_GET/do_POST
    below; the operation map reads their bodies unchanged.
    R03-39 W02: an EXPECTED failure reading stored data — a missing file, a file the account may not read, invalid UTF-8, malformed JSON or a
    damaged archive — answers a typed page instead (data-refusal=RECORD_*, 404/503): what could not be opened (the operation, and the file
    named relative to the workspace), whether anything was saved (a POST compares the workspace before and after), and what to do, in the
    page's language with a return link that keeps it. Nothing is repaired, moved or created. Every other exception keeps the generic 500."""
    import functools
    import sys

    @functools.wraps(fn)
    def run(self):
        before = _snapshot(self.server) if self.command == "POST" and getattr(self.server, "desk", None) is not None else None
        self._before = before                                                    # R03-40 lead: read by _with_saved_line for refusal pages built by views
        try:
            return fn(self)
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception as exc:                                                 # noqa: BLE001 -- last resort; typed refusals are handled inside
            route = urllib.parse.urlsplit(self.path).path
            route = route if re.fullmatch(r"/[a-z0-9/._-]{0,60}", route) and not route.startswith("/files/") else ("/files/" if route.startswith("/files/") else "(other path)")
            self.close_connection = True
            lang = "fr" if urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("lang", [""])[0] == "fr" else "en"
            if isinstance(exc, DeltaRefusal):                                    # a typed refusal raised again while its own page was built (e.g. the
                sys.stderr.write(f"yuclaw: refused {self.command} {route}: {exc.code}; details withheld\n")      # preparation banner reads the unreadable marker)
                L = lang; back = ("/projects", _desk.t("projects", L)) if route.startswith("/project") else ("/desk", _desk.t("desk", L)); st = _refusal_status(exc)
                saved = ""
                if st >= 500:                                                    # R0340-ERR-01: a stored-data failure page also says whether anything was saved
                    saved = f'<p data-saved><b>{esc(READ["saved"][L])}</b> {esc(_saved_text(self, before, L))}</p>'
                html_ = _desk.refusal_html(exc, L, back)
                html_ = html_.replace("</p>", "</p>" + saved, 1) if saved else html_
                try:
                    body = _desk.shell(L, "YUCLAW", "projects" if back[0] == "/projects" else "desk", html_)
                except Exception:                                                # noqa: BLE001 -- the shell reads workspace files that may be the cause
                    body = f'<!doctype html><html lang="{L}"><head><meta charset="utf-8"><title>YUCLAW</title></head><body>{html_}</body></html>'.encode("utf-8")
                return _write_page(self, st, body)
            code = _fault_code(exc)
            if code is not None:
                sys.stderr.write(f"yuclaw: refused {self.command} {route}: {code} ({type(exc).__name__}); details withheld\n")
                from v9.delta.contracts import READ_FAILURES
                return _write_page(self, READ_FAILURES[code], _read_failure_body(self, code, exc, lang, route, before))
            sys.stderr.write(f"yuclaw: unexpected {type(exc).__name__} while answering {self.command} {route}; details withheld\n")
            h, b = UNEXPECTED[lang]
            saved = ""
            if self.command == "POST":                                           # R03-45 lead (R0345-ZC-05): a failed action also says whether anything was saved
                try:
                    st_ = _saved_text(self, before, lang)
                except Exception:                                                # noqa: BLE001 -- the snapshot reads the workspace that may be the cause
                    st_ = READ["post_unread"][lang]
                saved = f'<p data-saved><b>{esc(READ["saved"][lang])}</b> {esc(st_)}</p>'
            body = f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><title>{esc(h)}</title></head><body><h1>{esc(h)}</h1><p role="alert" data-refusal="UNEXPECTED">{esc(b)}</p>{saved}<p><a href="/?lang={lang}">YUCLAW</a></p></body></html>'.encode("utf-8")
            try:                                                                 # a plain page: the shared shell and the preparation banner read workspace files that may be the cause
                self.send_response(500)
                for k, v in (("Content-Type", "text/html; charset=utf-8"), ("Content-Security-Policy", CSP), ("X-Content-Type-Options", "nosniff"), ("Cache-Control", "no-store"), ("Content-Length", str(len(body)))):
                    self.send_header(k, v)
                self.end_headers(); self.wfile.write(body)
            except Exception:                                                    # noqa: BLE001 -- the answer may already be under way
                pass
            return None
    return run


Handler.do_GET = _guarded(Handler.do_GET)
Handler.do_POST = _guarded(Handler.do_POST)


def _posting(fn):
    """R03-43 xn (R0343-XN-PRIV-01): while a POST is answered, pages know it (desk.LANG_PATH.post) and carry the form token for their
    language-switch form; free-text values the user typed are then kept out of every link address on the page."""
    import functools

    @functools.wraps(fn)
    def run(self):
        _desk.LANG_PATH.post = True; _desk.LANG_PATH.csrf = self.server.csrf; _desk.LANG_PATH.form_csrf = self.server.csrf
        try:
            return fn(self)
        finally:
            _desk.LANG_PATH.post = False; _desk.LANG_PATH.csrf = ""; _desk.LANG_PATH.form_csrf = ""
    return run


Handler.do_POST = _posting(Handler.do_POST)


def serve(workspace, out_dir, port=8766, host="127.0.0.1", batch_file=None, brief_dir=None, desk_dir=None, egress_lock=None, profile=None, _listen_fd=None, _on_server=None,
          _linlock=False):
    """R03-52 xp (XP-START-KIND-01): what this start asked for and by what (startrec.resolve: command line, environment, the workspace's
    start setting, nothing), what is in effect once started (startrec.started) and every refusal before serving (startrec.refused, in the
    workspace's start record) are kept apart for AI Protection. A refused start still starts nothing."""
    import errno as _errno
    from v9.delta import startrec as _sr
    state = {"serving": False, "req": None}
    try:
        return _serve(workspace, out_dir, port, host, batch_file, brief_dir, desk_dir, egress_lock, profile, _listen_fd, _on_server, state, _linlock)
    except DeltaRefusal as exc:
        if not state["serving"]:
            _sr.refused(exc.code, str(exc), state["req"] or {"requested_profile": profile, "requested_by": "UNKNOWN"}, desk_dir)
        raise
    except OSError as exc:
        if not state["serving"] and exc.errno == _errno.EADDRINUSE:
            _sr.refused("PORT_IN_USE", "the port is already in use by another program", state["req"] or {"requested_profile": profile, "requested_by": "UNKNOWN"}, desk_dir)
        raise


def _serve(workspace, out_dir, port, host, batch_file, brief_dir, desk_dir, egress_lock, profile, _listen_fd, _on_server, state, _linlock=False):
    import os as _os
    from v9.delta import netlock as _nl, startrec as _sr
    if _listen_fd is None:
        req = _sr.resolve(profile, egress_lock, desk_dir)                     # may refuse: an unreadable workspace start setting is never guessed
    else:                                                                      # the macOS sandboxed server child: started by its launcher with an explicit profile
        req = {"requested_profile": profile or "default", "requested_by": "LAUNCHER", "egress_lock_requested_by": "LAUNCHER" if egress_lock else None,
               "workspace_default": None}
    state["req"] = req; profile_arg = profile; profile = req["requested_profile"]
    _sr.begin(req, desk_dir)
    try:
        prof = _nl.profile_of(profile)                                     # R03-49 wp: an unknown profile is refused before anything starts
    except ValueError as exc:
        raise DeltaRefusal("PROFILE_UNKNOWN", f"{exc}; nothing was started") from None
    if prof == "private" and host not in LOOPBACK:
        raise DeltaRefusal("LOOPBACK_ONLY", f"the private profile listens on loopback only, not {host!r}; nothing was started")
    if _listen_fd is None:
        from v9.delta import macpriv as _mp
        if _mp.wanted(prof, egress_lock):                                  # R03-50 wa: macOS private/locked start = launcher + sandboxed server (no nesting)
            return _mp.launch({"workspace": workspace, "out_dir": out_dir, "port": port, "host": host, "batch_file": batch_file, "brief_dir": brief_dir,
                               "desk_dir": desk_dir, "egress_lock": egress_lock}, profile=prof)
        from v9.delta import linlock as _ll
        if _linlock and _ll.wanted(prof, egress_lock):                    # R03-52 xp (XP-SRV-WRITE-01): Linux locked start from the command line =
            import signal as _sig                                          # launcher (private scratch, canaries, cleanup) + server child with the
            rc = _ll.launch({"workspace": workspace, "out_dir": out_dir, "port": port, "host": host, "batch_file": batch_file,   # file-write limit
                             "brief_dir": brief_dir, "desk_dir": desk_dir, "egress_lock": egress_lock}, profile=prof, profile_arg=profile_arg)
            if rc < 0:                                                     # the server child ended by a signal: end the same way
                _sig.signal(-rc, _sig.SIG_DFL); _os.kill(_os.getpid(), -rc)
            if rc:
                raise SystemExit(rc)
            return None
    srv = DeltaServer(workspace, out_dir, host, port, batch_file=batch_file, brief_dir=brief_dir, desk_dir=desk_dir, listen_fd=_listen_fd)
    if prof == "private":
        _os.environ["YUCLAW_OFFLINE"] = "1"                               # explicit offline operation of THIS process (public-source fetches deferred)
    if _listen_fd is None and __import__("sys").platform.startswith("linux"):
        from v9.delta import isolation as _iso
        _iso.namespaces_status()                                           # R03-52 xp (XP-NS-DETECT-01): observed once at start, before any lock or thread; shown on AI Protection
    if _listen_fd is not None:                                             # R03-50 wa: the macOS server child; sandboxed and self-checked before this line (macpriv)
        from v9.delta import isolation as _iso
        if _on_server is not None:
            _on_server(srv)
        cap = _iso.capability()                                            # through the launcher (the reader runs there, as a sibling)
        print("server sandbox (macOS, UNVERIFIED_ON_MAC) applied before start: no outbound network, no unix sockets, no new programs in this server process; "
              "LibreOffice recalculation is not started; reader jobs run at the launcher", flush=True)
        if prof == "private":
            print("private profile: offline (YUCLAW_OFFLINE=1), loopback UI only, server sandbox required and on, protected reader "
                  + ("available" if cap.get("available") else "UNAVAILABLE (document imports are refused)"), flush=True)
    elif _nl.requested(egress_lock, prof):                                 # R03-48 wp: opt-in; refuse to serve rather than serve unlocked
        from v9.delta import isolation as _iso
        _iso.capability()                                                  # the reader's live probe needs its local canaries: run it before locking
        from v9.delta import linlock as _ll
        scope = _ll.child_scope()                                          # R03-52 xp: the write locations, when started by the Linux launcher
        try:
            _nl.apply(srv.server_address[1], profile=prof, write_scope=scope)
        except _nl.WriteLimitError as exc:
            srv.server_close()
            raise DeltaRefusal("WRITE_LIMIT_UNAVAILABLE", f"the file-write limit could not be applied or verified ({exc}); the server was not started") from None
        except OSError as exc:
            srv.server_close()
            raise DeltaRefusal("EGRESS_LOCK_UNAVAILABLE", f"the outbound-connection lock could not be applied ({exc}); the server was not started") from None
        if scope is None and __import__("sys").platform.startswith("linux"):   # no locked server without the write limit on Linux (not started
            srv.server_close()                                                     # through the command line's launcher: refused, never unlimited)
            raise DeltaRefusal("WRITE_LIMIT_UNAVAILABLE", "this locked start was not made through the start command, so its file-write limit is missing; the server was not started")
        print("egress lock applied: no outbound TCP, no new listener, no UDP/raw/netlink/unix sockets in this server process; LibreOffice recalculation is not started", flush=True)
        print("file-write limit applied: this server writes only in its workspace folders and its own temporary folder (checked against canaries)", flush=True)
        if prof == "private":
            print("private profile: offline (YUCLAW_OFFLINE=1), loopback UI only, outbound lock required and on, protected reader "
                  + ("available" if _iso.last_status() and _iso.last_status().get("available") else "UNAVAILABLE (document imports are refused)"), flush=True)
    from v9.delta import isolation as _iso2
    _lk = _nl.state(); _cap = _iso2.last_status() or {}
    _sr.started({"locked": bool(_lk.get("applied") and _lk.get("self_check_passed")), "lock_applied_at": _lk.get("applied_at"), "lock_mechanism": _lk.get("mechanism"),
                 "reader_available": _cap.get("available") if _cap else None, "reader_checked_at": _cap.get("checked_at") if _cap else None})
    state["serving"] = True
    print(f"delta workbench on http://{host}:{srv.server_address[1]}/ pid={_os.getpid()} instance={srv.instance} (loopback only; Ctrl-C to stop)", flush=True)
    try:
        srv.serve_forever()
    finally:
        srv.server_close()

# R03-43 xl: French typography (’ and U+00A0 before ; : ! ?) of this module's French display tables; keys, codes and stored records unchanged
from v9.delta import frtypo as _frtypo  # noqa: E402
_frtypo.fr_tables(S)
