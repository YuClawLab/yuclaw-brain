"""R03-52 xj (R0352-XJ-QPRG-01; MASTER s4 "Correct what customers see" item 5, NF-R0351-02): the question builder's preview as a short-lived,
workspace-bound, server-side record reached by an opaque address (POST -> 303 -> GET /question?pv=<id>).

Before (R03-51 xp, XP-QBUILD-POST-01) the builder posted its fields and the preview was the POST answer: typed values stayed out of the
address, but browser Back, Forward and reload then showed the browser's "Confirm form resubmission" page (ERR_CACHE_MISS) and a
journey driver had to restore the form bytes to continue. Now the POST stores what was typed here, in this server process's memory, and
redirects to an address that carries only a random id and the page language. The preview page is an ordinary GET: Back, Forward, reload,
a second tab and the language switch reopen it; nothing typed (amounts, notes, dates, names) is ever in an address, a Referer, a log line
(the server writes no request log) or a link.

Properties (tested in tests/test_v10_r0352_xj_question_prg.py):
  * workspace-bound: one store per server (one workspace); a record also keeps the workspace root and is refused under another one;
  * short-lived: an open preview lives TTL seconds; afterwards its address answers 410 with a plain page (nothing saved, open the editor);
  * cancel: the preview's Cancel button forgets the typed values at once (410 afterwards);
  * confirm once: the first confirmation that saves marks the preview SAVED with the saved address; every later confirmation of the same
    preview (second tab, Back + confirm, browser resend) opens that same saved draft and writes nothing;
  * bounded: at most MAX records (the oldest are dropped first), memory only: a restart forgets every preview (and the form token).
Nothing here writes a file; saving still goes through question_view.save_post and authoring.save with all their checks (stale version,
derived-input token, project duplicate rule)."""
from __future__ import annotations

import secrets
import threading
import time
from collections import OrderedDict

TTL = 30 * 60                       # an open preview: 30 minutes from the last time it was stored
KEEP = 24 * 60 * 60                 # a saved or cancelled preview's tombstone (no typed values kept): Back + confirm stays idempotent for a day
MAX = 256
OPEN, SAVED, CANCELLED, EXPIRED, MISSING = "OPEN", "SAVED", "CANCELLED", "EXPIRED", "MISSING"
_ID_OK = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")


class PreviewStore:
    def __init__(self, root, clock=time.monotonic):
        self.root = str(root); self._d = OrderedDict(); self._lock = threading.RLock(); self.clock = clock

    def put(self, fields: dict, lang: str) -> str:
        """Store what the builder posted (parsed form: key -> list of values); returns the new opaque id."""
        pv = secrets.token_urlsafe(18)
        with self._lock:
            self._d[pv] = {"state": OPEN, "fields": {k: list(v) for k, v in fields.items()}, "lang": "fr" if lang == "fr" else "en", "root": self.root,
                           "at": self.clock(), "company": _first(fields, "company").upper(), "pid": _first(fields, "pid"), "location": None}
            while len(self._d) > MAX:
                self._d.popitem(last=False)
        return pv

    def get(self, pv: str, root=None) -> dict:
        """{"state": OPEN|SAVED|CANCELLED|EXPIRED|MISSING, ...}; an OPEN record carries its fields; other states never carry typed values."""
        if not isinstance(pv, str) or not 16 <= len(pv) <= 64 or not set(pv) <= _ID_OK:
            return {"state": MISSING}
        with self._lock:
            r = self._d.get(pv)
            if r is None or (root is not None and str(root) != r["root"]):
                return {"state": MISSING}
            age = self.clock() - r["at"]
            if r["state"] == OPEN and age > TTL:
                self._tomb(r, EXPIRED)
            elif r["state"] != OPEN and age > KEEP:
                del self._d[pv]; return {"state": MISSING}
            return {k: (dict(v) if isinstance(v, dict) else v) for k, v in r.items()}

    def cancel(self, pv: str) -> dict:
        with self._lock:
            r = self._d.get(pv)
            if r is not None and r["state"] == OPEN:
                self._tomb(r, CANCELLED)
            return self.get(pv)

    def confirm(self, pv: str, save):
        """Run save() (returns the saved address) for an OPEN preview exactly once; (state, address). A SAVED preview returns its address
        without calling save(); any other state returns (state, None) and save() is not called. Serialised per store."""
        with self._lock:
            r = self.get(pv)
            if r["state"] == SAVED:
                return SAVED, r["location"]
            if r["state"] != OPEN:
                return r["state"], None
            loc = save()                                                # a refusal propagates: the preview stays OPEN (fix and confirm again)
            rr = self._d.get(pv)
            if rr is not None:
                self._tomb(rr, SAVED); rr["location"] = loc
            return OPEN, loc

    def _tomb(self, r, state):
        r["state"] = state; r["fields"] = {}; r["at"] = self.clock()     # the typed values are forgotten as soon as the preview closes


def _first(fields, k) -> str:
    v = fields.get(k)
    v = v[0] if isinstance(v, list) and v else v
    return (v or "").strip() if isinstance(v, str) else ""


def store_for(server) -> PreviewStore:
    """The server's own store (created on first use), bound to the server's workspace."""
    st = getattr(server, "_question_previews", None)
    if st is None:
        root = getattr(getattr(server, "desk", None), "root", None) or getattr(getattr(server, "store", None), "root", "")
        st = server._question_previews = PreviewStore(root)
    return st


GONE = {"en": {"h": "This preview is no longer available",
               EXPIRED: "This preview was open for more than 30 minutes, so what was typed in it has been forgotten.",
               CANCELLED: "This preview was cancelled, so what was typed in it has been forgotten.",
               MISSING: "This preview is not known to YUCLAW: it may be from before a restart, from another workspace, or its address is incomplete.",
               "saved": "Nothing was saved.", "next": "Open the question editor again and preview your question.", "open": "Open the question editor", "desk": "Research desk"},
        "fr": {"h": "Cet aperçu n’est plus disponible",
               EXPIRED: "Cet aperçu est resté ouvert plus de 30 minutes ; ce qui y avait été saisi a donc été oublié.",
               CANCELLED: "Cet aperçu a été annulé ; ce qui y avait été saisi a donc été oublié.",
               MISSING: "YUCLAW ne connaît pas cet aperçu : il date peut-être d’avant un redémarrage, d’un autre espace de travail, ou son adresse est incomplète.",
               "saved": "Rien n’a été enregistré.", "next": "Rouvrez l’éditeur de questions et prévisualisez votre question.", "open": "Ouvrir l’éditeur de questions", "desk": "Bureau de recherche"}}
SAVED_NOTE = {"en": {"s": "This preview has already been saved.", "open": "Open the saved draft", "again": "Confirming again opens the same draft; nothing is saved twice."},
              "fr": {"s": "Cet aperçu a déjà été enregistré.", "open": "Ouvrir le brouillon enregistré", "again": "Confirmer de nouveau ouvre le même brouillon ; rien n’est enregistré deux fois."}}
CANCEL = {"en": "Cancel this preview (forget what was typed)", "fr": "Annuler cet aperçu (oublier la saisie)"}


def gone_page(lang, rec) -> bytes:
    """The 410 page of a preview that is closed or unknown: what happened, that nothing was saved, and the way back (ids only)."""
    from v9.delta import desk as K
    L = "fr" if lang == "fr" else "en"; W = GONE[L]; e = K.esc; st = rec.get("state") if rec.get("state") in (EXPIRED, CANCELLED) else MISSING
    q = {k: rec[k] for k in ("company", "pid") if rec.get(k)}
    body = (f'<section role="alert" data-preview-state="{e(st)}" aria-labelledby="h-pv"><h2 id="h-pv">{e(W["h"])}</h2><p>{e(W[st])}</p>'
            f'<p data-saved="0"><b>{e(W["saved"])}</b></p><p data-next-action="PREVIEW_GONE">{e(W["next"])}</p></section>'
            f'<p><a href="{e(K.href("/question", L, q))}">{e(W["open"])}</a> · <a href="{e(K.href("/desk", L, {}))}">{e(W["desk"])}</a></p>')
    return K.shell(L, W["h"], "desk", body, {}, None)
