"""R03-52 xp (XP-GETFORM-PRG-01; lead order item 5, ENG-R0352-09 follow-up): read-only forms whose fields carry what the user TYPED
(amounts, quotes, notes, weights, search words, labels) are sent by POST to /form/view and answered by POST-redirect-GET: the server keeps
the fields here, in this server process's memory, under a random id, and redirects to the form's own read-only page with only that id and
the language in the address (GET <page>?fs=<id>&lang=..). The page then reads exactly as before from the kept fields.

So a typed value never enters an address, the browser history, a Referer, a bookmark or the language-switch link; Back, Forward, reload,
a second tab and the language switch reopen the same answer. Same shape as R03-52 xj's question preview (qpreview.py), for every other
read-only form (R03-52 xj: the question/scenario/funding views too).

Properties: one store per server (one workspace; a kept form also records the workspace root and is refused under another); the id is
bound to the page it was made for (another page answers 410); kept TTL seconds from the last use; bounded (oldest first); memory only (a
restart forgets every kept form); nothing is written to disk. Only pages in TARGETS are accepted: a form for any other page is refused."""
from __future__ import annotations

import secrets
import threading
import time
from collections import OrderedDict

TTL = 30 * 60
MAX = 256
MAX_FIELDS = 400
MAX_VALUE = 8000
_ID_OK = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")

# The read-only GET pages whose forms carry typed values (classification: tests/data/r0352_xp_get_forms.json). Each renders and reads
# only; none saves on GET.
TARGETS = frozenset((
    "/desk", "/notebook", "/review/board", "/thesis", "/thesis/context",
    "/project/etf", "/project/etfcmp", "/project/events", "/project/financing", "/project/context", "/project/support",
    "/project/holdings", "/project/recon", "/project/batch", "/project/sources", "/project/sensitivity",
    # R03-52 xj (XJ-PRG-01; lead order): the question/scenario/funding views' typed-value forms, the thesis page's link-form into the
    # funding plan editor (/project/funding renders the editor and saves nothing on GET), the legacy brief-server /scenario page and the
    # proposal check (lead decision; it saves nothing: its reject only shows "nothing written").
    "/question/inverse", "/project/funding", "/project/funding/debt", "/project/funding/search", "/project/funding/undated",
    "/project/funding/dilution", "/project/funding/stress", "/project/funding/inverse", "/scenario", "/review/proposal/check",
))
# R03-52 xj: an id kept for one page also answers its download twin (the same fields, another format); never another page.
TWINS = {"/scenario/export": "/scenario"}


class FormStore:
    def __init__(self, root, clock=time.monotonic):
        self.root = str(root); self._d = OrderedDict(); self._lock = threading.RLock(); self.clock = clock

    def put(self, path: str, fields: dict) -> str:
        """Keep the fields (key -> list of str) for `path`; returns the opaque id. Raises ValueError when the form is not acceptable."""
        if path not in TARGETS:
            raise ValueError("not a read-only form page")
        clean = {}
        for k, vs in list(fields.items())[:MAX_FIELDS]:
            if k in ("fs", "csrf", "to"):
                continue
            clean[str(k)[:200]] = [str(v)[:MAX_VALUE] for v in (vs if isinstance(vs, list) else [vs])][:200]
        fs = secrets.token_urlsafe(18)
        with self._lock:
            self._d[fs] = {"path": path, "fields": clean, "root": self.root, "at": self.clock()}
            while len(self._d) > MAX:
                self._d.popitem(last=False)
        return fs

    def get(self, fs: str, path: str, root=None):
        """The kept fields for this page, or None (unknown, expired, other page, other workspace)."""
        if not isinstance(fs, str) or not (8 <= len(fs) <= 64) or not set(fs) <= _ID_OK:
            return None
        with self._lock:
            r = self._d.get(fs)
            if r is None:
                return None
            if self.clock() - r["at"] > TTL:
                self._d.pop(fs, None); return None
            if r["path"] != TWINS.get(path, path) or (root is not None and str(root) != r["root"]):
                return None
            r["at"] = self.clock(); self._d.move_to_end(fs)
            return {k: list(v) for k, v in r["fields"].items()}


_lock = threading.Lock()


def store_for(server) -> FormStore:
    with _lock:
        s = getattr(server, "_formstate", None)
        if s is None:
            s = FormStore(getattr(getattr(server, "desk", None), "root", "")); server._formstate = s
        return s


GONE = {"en": ("This answer is no longer kept", "What you typed in this form is kept only for 30 minutes and only while this program runs. Nothing was saved. Open the page again and fill in the form."),
        "fr": ("Cette réponse n’est plus conservée", "Ce que vous avez saisi dans ce formulaire n’est conservé que 30 minutes et seulement tant que ce programme tourne. Rien n’a été enregistré. Rouvrez la page et remplissez à nouveau le formulaire.")}


BAD = {"en": ("This form cannot be answered here", "Only the forms of pages that read (and never save) are answered this way. Nothing was saved."),
       "fr": ("Ce formulaire ne peut pas être traité ici", "Seuls les formulaires des pages qui lisent (et n’enregistrent jamais) sont traités ainsi. Rien n’a été enregistré.")}


def bad_body(lang: str) -> str:
    from v9.delta import desk as K
    h, p = BAD["fr" if lang == "fr" else "en"]
    return f'<section data-form-state="REFUSED"><h2>{K.esc(h)}</h2><p>{K.esc(p)}</p></section>'


def gone_body(lang: str) -> str:
    from v9.delta import desk as K
    h, p = GONE["fr" if lang == "fr" else "en"]
    return f'<section data-form-state="GONE"><h2>{K.esc(h)}</h2><p>{K.esc(p)}</p></section>'
