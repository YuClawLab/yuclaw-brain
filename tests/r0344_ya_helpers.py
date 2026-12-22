"""R03-44 ya: shared helpers for the AI Protection tests (unittest-compatible, no pytest). FICTIONAL workspaces only."""
import contextlib
import hashlib
import html as _html
import pathlib
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from unittest import mock

FORBIDDEN = [r"\b\d{1,3} ?%", r"score: ?\d", r"secure\b", r"sécurisé", r"Canadian[- ]hosted", r"hébergé au Canada", r"100 ?% offline", r"total protection", r"protection totale",
             r"guaranteed privacy", r"confidentialité garantie", r"verified Canadian hosting", r"hébergement canadien vérifié", r"complete isolation", r"isolation complète"]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OPENER = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}))


class Served:
    """A DeltaServer on a fictional practice workspace, on a random loopback port, in this process."""

    def __init__(self, workspace, out, desk):
        from v9.delta.web import DeltaServer
        self.srv = DeltaServer(workspace, out, port=0, desk_dir=desk); self.port = self.srv.server_address[1]
        self.t = threading.Thread(target=self.srv.serve_forever, daemon=True); self.t.start()

    @property
    def csrf(self):
        return self.srv.csrf

    def req(self, path, data=None, **q):
        u = f"http://127.0.0.1:{self.port}{path}" + (("&" if "?" in path else "?") + urllib.parse.urlencode(q) if q else "")
        body = urllib.parse.urlencode(dict(data, csrf=self.srv.csrf) if "csrf" not in data else data).encode() if data is not None else None
        try:
            with OPENER.open(urllib.request.Request(u, data=body), timeout=60) as r:
                return r.status, r.read().decode("utf-8", "replace"), dict(r.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace"), dict(e.headers)

    def close(self):
        self.srv.shutdown(); self.srv.server_close(); self.t.join(5)


def text(h):
    """Visible text: tags removed, ASCII whitespace collapsed (U+00A0 kept)."""
    return re.sub(r"[ \t\r\n]+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(style|script)[^>]*>.*?</\1>", " ", h))))


def tree(root):
    root = pathlib.Path(root)
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.rglob("*")) if p.is_file() and not p.name.endswith(".lock")}


def changed(a, b):
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


@contextlib.contextmanager
def provider_calls():
    """Counts every way this build can reach a model or provider adapter: the provider adapters themselves, their gate, the routing
    model step and the assist model fallback (a call with a provider). Yields the list of calls (empty = no provider reached)."""
    from v9.delta import assist as AS, providers as PV, routing as RT
    calls = []
    real_assist = AS.assist

    def rec(name, real=None):
        def f(*a, **k):
            calls.append(name)
            return real(*a, **k) if real else None
        return f

    def assist_spy(view, request, **k):
        if k.get("provider") is not None:
            calls.append("assist.provider")
        return real_assist(view, request, **k)
    with mock.patch.object(PV.OfflineFixtureProvider, "extract", rec("OfflineFixtureProvider.extract")), \
            mock.patch.object(PV.OllamaProvider, "_request", rec("OllamaProvider._request")), \
            mock.patch.object(PV.ProviderGate, "check", rec("ProviderGate.check")), \
            mock.patch.object(RT.Router, "_model", rec("Router._model")), \
            mock.patch.object(AS, "assist", assist_spy):
        yield calls


@contextlib.contextmanager
def no_outbound():
    """Refuses (and records) any socket connection that is not to the loopback address, in this process."""
    import socket
    real = socket.socket.connect
    seen = []

    def connect(self, addr):
        host = addr[0] if isinstance(addr, tuple) else str(addr)
        if host not in ("127.0.0.1", "::1", "localhost") and not str(host).startswith("/"):
            seen.append(str(addr)); raise OSError("outbound connection refused by the R03-44 ya test")
        return real(self, addr)
    with mock.patch.object(socket.socket, "connect", connect):
        yield seen


def nav_links(h):
    m = re.search(r"<nav aria-label='sections'>(.*?)</nav>", h, re.S)
    return [(_html.unescape(a), _html.unescape(re.sub(r"<[^>]+>", "", t_)), " aria-current" in rest) for a, rest, t_ in re.findall(r'<a href="([^"]+)"([^>]*)>(.*?)</a>', m.group(1) if m else "")]
