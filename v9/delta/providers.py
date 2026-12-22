"""Provider gate and adapters. At most two providers per task, each pinned to a model version. An offline fixture
provider always exists; a loopback-only Ollama adapter is the local path. No source text leaves the machine unless the
task's egress policy and provider list permit it; the hard task budget (operations, egress bytes, cost) is enforced
before any call. Extraction output is *candidates* — raw Fact dicts marked MODEL_EXTRACTED — never accepted facts.
Conflicting candidates are routed to review, not resolved by majority."""
from __future__ import annotations

import hashlib
import json
import urllib.parse
import urllib.request
from decimal import Decimal

from v9.delta.contracts import DeltaRefusal
from v9.delta.store import DeltaStore

LOOPBACK = ("127.0.0.1", "localhost", "::1", "[::1]")


class ProviderGate:
    def __init__(self, store: DeltaStore, task: dict):
        self.store, self.task = store, task

    def _spent(self) -> dict:
        evs = [c for c in self.store.records("CostEvent") if c["task_id"] == self.task["task_id"] and c["provider"]]
        return {"operations": len(evs), "egress": sum(c["bytes_egressed"] or 0 for c in evs),
                "cost": sum((Decimal(str(c["cost_usd"])) for c in evs if c["cost_usd"] is not None), Decimal(0))}

    def check(self, provider, *, payload_bytes: int, includes_source_text: bool, expected_cost_usd: str | None = None) -> dict:
        allowed = {p["name"]: p for p in self.task["permitted_providers"]}
        if provider.name not in allowed:
            raise DeltaRefusal("PROVIDER_NOT_PERMITTED", f"{provider.name} is not in the task's permitted providers {sorted(allowed)}")
        if allowed[provider.name]["model_version"] != provider.model_version:
            raise DeltaRefusal("MODEL_VERSION_NOT_PINNED", f"task pins {allowed[provider.name]['model_version']}, adapter reports {provider.model_version}")
        from v9.delta import controls, netlock
        if netlock.locked():                                                  # R03-52 xp (XP-PROVIDER-LOCKED-01): the outbound lock refuses every
            raise DeltaRefusal("EGRESS_REFUSED", "the outbound lock is on in this process: no model server can be reached, local or remote; nothing was sent")
        if provider.local is not True and controls.offline():
            raise DeltaRefusal("EGRESS_REFUSED", "offline mode forbids remote processing")
        if provider.local is not True:
            if self.task["local_storage_policy"]["egress"] == "NONE":
                raise DeltaRefusal("EGRESS_REFUSED", "task egress policy is NONE; only local providers may run")
            if includes_source_text and not allowed[provider.name].get("source_text_permitted", False):
                raise DeltaRefusal("EGRESS_REFUSED", f"source text may not be sent to {provider.name} (source_text_permitted is not set at task level)")
        b = self.task["budget"]; spent = self._spent()
        if spent["operations"] + 1 > b["max_operations"]:
            raise DeltaRefusal("BUDGET_EXCEEDED", f"operations {spent['operations']} + 1 > {b['max_operations']}")
        if provider.local is not True and spent["egress"] + payload_bytes > b["max_egress_bytes"]:
            raise DeltaRefusal("BUDGET_EXCEEDED", f"egress {spent['egress']} + {payload_bytes} > {b['max_egress_bytes']} bytes")
        if expected_cost_usd is not None and spent["cost"] + Decimal(expected_cost_usd) > Decimal(b["max_cost_usd"]):
            raise DeltaRefusal("BUDGET_EXCEEDED", f"cost {spent['cost']} + {expected_cost_usd} > {b['max_cost_usd']} USD")
        return {"spent": {k: str(v) for k, v in spent.items()}, "budget": b}


class OfflineFixtureProvider:
    """Deterministic: candidates keyed by sha256 of the input text. No network, no cost."""
    name = "offline-fixture"; model_version = "fixture/1"; local = True; sdk_version = "none"

    def __init__(self, mapping: dict | None = None):
        self.mapping = mapping or {}

    def extract(self, text: str, *, prompt_version: str) -> dict:
        key = hashlib.sha256(text.encode("utf-8")).hexdigest()
        cands = [dict(c, support_review_status="MODEL_EXTRACTED") for c in self.mapping.get(key, [])]
        return {"candidates": cands, "provider": self.name, "model_version": self.model_version, "prompt_version": prompt_version, "cost_usd": "0", "bytes_egressed": 0, "input_sha256": key}


class OllamaProvider:
    """Loopback-only local model, EXPERIMENTAL (R03-17a bounded transport). Nothing is sent until extract() is called.

    Identity: a reported model NAME is only a consistency check. The caller must configure `expected_digest` (the digest the local
    server reports for this model tag, e.g. 'sha256:…'); before the call and again after it the server's /api/tags entry for the
    tag is read and compared, and the result is discarded if the digest is absent, different, or moved. A missing expected digest
    refuses the call with a setup explanation. The digest is SERVER-REPORTED: it is not an independent measurement of the weights
    actually loaded, and the same local server remains trusted for that report. Ollama cannot address a model by digest, so the
    before/after comparison is used; nothing is ever pinned automatically, installed, downloaded or changed.

    Transport: http.client to a validated LITERAL loopback IP only (no host names, so no DNS or hosts-file lookup), no proxy
    (environment settings are never read), no redirect (any 3xx is refused), `Accept-Encoding: identity` (a non-identity
    Content-Encoding is refused), non-streaming, `Connection: close`. Bounds (the order's ceilings): request body 64 KiB, response
    body 1 MiB counted on the bytes actually received (Content-Length is never trusted on its own; chunked bodies are counted
    too), response headers 64 KiB, connect timeout 5 s, idle-read timeout 30 s, absolute deadline 120 s for the whole call
    including both digest checks (enforced on the socket between reads; the socket is closed when the deadline passes — no
    thread is left running). JSON is parsed with duplicate keys refused, bounded nesting and collection sizes."""
    name = "ollama"; local = True; sdk_version = "http.client"
    LIMITS = {"request_body": 64 * 1024, "response_body": 1024 * 1024, "headers": 64 * 1024, "connect_timeout_s": 5, "idle_read_timeout_s": 30, "total_deadline_s": 120,
              "json_depth": 32, "json_items": 20000}

    def __init__(self, model_version: str, url: str = "http://127.0.0.1:11434", *, opener=None, timeout: int = 120, keep_alive: str | None = None,
                 expected_digest: str | None = None, deadline_s: float | None = None, idle_s: float | None = None, connect_s: float | None = None):
        self.host, self.port = _literal_loopback(url)
        self.model_version, self.url = model_version, f"http://{_hostport(self.host, self.port)}"
        self.keep_alive = keep_alive          # "0" unloads the model right after the call (shared production daemon)
        self.expected_digest = expected_digest
        L = self.LIMITS
        self.deadline_s = min(float(deadline_s if deadline_s is not None else timeout), L["total_deadline_s"])    # a stricter caller value is kept
        self.idle_s = min(float(idle_s if idle_s is not None else L["idle_read_timeout_s"]), L["idle_read_timeout_s"])
        self.connect_s = min(float(connect_s if connect_s is not None else L["connect_timeout_s"]), L["connect_timeout_s"])
        if opener is not None:
            raise DeltaRefusal("PROVIDER_TRANSPORT", "the injectable urllib opener was removed (R03-17a): the bounded transport is the only path")

    def _request(self, method: str, path: str, body: bytes | None, deadline: float) -> bytes:
        import http.client
        import socket
        import time
        if body is not None and len(body) > self.LIMITS["request_body"]:
            raise DeltaRefusal("PROVIDER_REQUEST_TOO_LARGE", f"request body {len(body)} bytes > {self.LIMITS['request_body']}; nothing was sent")
        from v9.delta import netlock
        if netlock.locked():                                                  # R03-52 xp: also without a gate; refused before any connection
            raise DeltaRefusal("EGRESS_REFUSED", "the outbound lock is on in this process: the local model server is not contacted; nothing was sent")
        left = deadline - time.monotonic()
        if left <= 0:
            raise DeltaRefusal("PROVIDER_DEADLINE", f"the {self.deadline_s:g} s deadline passed before {path}")
        conn = http.client.HTTPConnection(self.host, self.port, timeout=min(self.connect_s, left))
        try:
            try:
                conn.connect()
            except OSError as exc:
                raise DeltaRefusal("PROVIDER_UNREACHABLE", f"local model server not reachable on {self.url} ({type(exc).__name__})") from None
            sock = conn.sock                                              # kept: http.client drops conn.sock when the response closes the connection
            sock.settimeout(max(0.01, min(self.idle_s, deadline - time.monotonic())))
            hdrs = {"Accept-Encoding": "identity", "Connection": "close", "Accept": "application/json"}
            if body is not None:
                hdrs["Content-Type"] = "application/json"
            try:
                conn.request(method, path, body=body, headers=hdrs)
                r = conn.getresponse()
            except (OSError, http.client.HTTPException) as exc:
                raise DeltaRefusal("PROVIDER_TRANSPORT", f"{path}: {type(exc).__name__}") from None
            hbytes = sum(len(k) + len(v) + 4 for k, v in r.getheaders())
            if hbytes > self.LIMITS["headers"]:
                raise DeltaRefusal("PROVIDER_HEADERS_TOO_LARGE", f"{path}: response headers {hbytes} bytes > {self.LIMITS['headers']}")
            if 300 <= r.status < 400:
                raise DeltaRefusal("PROVIDER_REDIRECT_REFUSED", f"{path}: HTTP {r.status}; redirects are never followed")
            if r.status != 200:
                raise DeltaRefusal("PROVIDER_HTTP_STATUS", f"{path}: HTTP {r.status} (the response body is not read or shown)")
            enc = (r.getheader("Content-Encoding") or "identity").strip().lower()
            if enc != "identity":
                raise DeltaRefusal("PROVIDER_ENCODING_REFUSED", f"{path}: Content-Encoding {enc[:20]!r}; identity only")
            cl = r.getheader("Content-Length")
            if cl is not None and (not cl.isdigit() or int(cl) > self.LIMITS["response_body"]):
                raise DeltaRefusal("PROVIDER_RESPONSE_TOO_LARGE", f"{path}: declared {cl[:20]!r} bytes > {self.LIMITS['response_body']}")
            got, buf = 0, []
            while True:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise DeltaRefusal("PROVIDER_DEADLINE", f"{path}: the {self.deadline_s:g} s deadline passed while reading")
                if r.isclosed():                                          # http.client closes the socket after the last body byte
                    break
                sock.settimeout(max(0.01, min(self.idle_s, left)))
                try:
                    chunk = r.read1(65536)
                except socket.timeout:
                    raise DeltaRefusal("PROVIDER_STALLED" if deadline - time.monotonic() > 0 else "PROVIDER_DEADLINE", f"{path}: no bytes for {self.idle_s:g} s") from None
                except (OSError, http.client.HTTPException) as exc:
                    raise DeltaRefusal("PROVIDER_TRANSPORT", f"{path}: {type(exc).__name__} while reading") from None
                if not chunk:
                    break
                got += len(chunk)
                if got > self.LIMITS["response_body"]:
                    raise DeltaRefusal("PROVIDER_RESPONSE_TOO_LARGE", f"{path}: more than {self.LIMITS['response_body']} bytes received")
                buf.append(chunk)
            if cl is not None and got != int(cl):
                raise DeltaRefusal("PROVIDER_TRANSPORT", f"{path}: {got} bytes received, {cl} declared")
            return b"".join(buf)
        finally:
            conn.close()

    def _digest(self, deadline: float) -> str | None:
        tags = parse_json_strict(self._request("GET", "/api/tags", None, deadline), what="/api/tags", limits=self.LIMITS)
        ms = tags.get("models") if isinstance(tags, dict) else None
        if not isinstance(ms, list):
            raise DeltaRefusal("PROVIDER_IDENTITY", "/api/tags has no models list")
        hit = [m for m in ms if isinstance(m, dict) and (m.get("name") == self.model_version or m.get("model") == self.model_version)]
        if len(hit) != 1:
            raise DeltaRefusal("PROVIDER_IDENTITY", f"the server lists {len(hit)} entries for {self.model_version!r}")
        d = hit[0].get("digest")
        return d if isinstance(d, str) and d else None

    def extract(self, text: str, *, prompt_version: str, prompt: str) -> dict:
        import time
        if not self.expected_digest:
            raise DeltaRefusal("PROVIDER_IDENTITY_NOT_CONFIGURED", "set expected_digest to the digest your local server reports for this model tag "
                               "(e.g. from `ollama list` / GET /api/tags); the experimental model path refuses a call whose model identity is not pinned")
        body = json.dumps({"model": self.model_version, "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": text}],
                           "stream": False, "think": False, "options": {"temperature": 0}, "format": "json"} | ({"keep_alive": self.keep_alive} if self.keep_alive is not None else {})).encode("utf-8")
        if len(body) > self.LIMITS["request_body"]:
            raise DeltaRefusal("PROVIDER_REQUEST_TOO_LARGE", f"request body {len(body)} bytes > {self.LIMITS['request_body']}; nothing was sent")
        deadline = time.monotonic() + self.deadline_s
        d0 = self._digest(deadline)
        if d0 != self.expected_digest:
            raise DeltaRefusal("PROVIDER_IDENTITY_MISMATCH", f"server-reported digest {str(d0)[:80]!r} is not the configured {self.expected_digest[:80]!r}; nothing was sent (never re-pinned automatically)")
        out = parse_json_strict(self._request("POST", "/api/chat", body, deadline), what="/api/chat", limits=self.LIMITS)
        if not isinstance(out, dict) or out.get("model") != self.model_version:
            raise DeltaRefusal("PROVIDER_IDENTITY_MISMATCH", f"response names model {str((out or {}).get('model') if isinstance(out, dict) else None)[:60]!r}, not {self.model_version!r}")
        d1 = self._digest(deadline)
        if d1 != d0:
            raise DeltaRefusal("PROVIDER_IDENTITY_MOVED", "the server-reported digest changed during the call; the result is discarded")
        msg = out.get("message")
        content = msg.get("content") if isinstance(msg, dict) else None
        if not isinstance(content, str):
            raise DeltaRefusal("UNPARSED_MODEL_OUTPUT", "no message content")
        cands = parse_model_content(content)
        return {"candidates": cands, "provider": self.name, "raw_content": content, "eval_count": out.get("eval_count"), "prompt_eval_count": out.get("prompt_eval_count"),
                "total_duration_ns": out.get("total_duration"), "model_version": self.model_version, "server_reported_digest": d1,
                "identity_basis": "SERVER_REPORTED_DIGEST (checked before and after; not an independent measurement of the loaded weights)",
                "prompt_version": prompt_version, "cost_usd": None, "bytes_egressed": 0, "input_sha256": hashlib.sha256(text.encode()).hexdigest(), "transport_limits": dict(self.LIMITS)}


def _literal_loopback(url: str) -> tuple:
    import ipaddress
    try:
        u = urllib.parse.urlsplit(url)
        port = u.port or 11434
    except ValueError:
        raise DeltaRefusal("NON_LOOPBACK_PROVIDER", "unparseable provider URL") from None
    if u.scheme != "http" or u.username or u.password or (u.path not in ("", "/")) or u.query or u.fragment:
        raise DeltaRefusal("NON_LOOPBACK_PROVIDER", f"Ollama adapter only talks to http://<literal loopback IP>:<port> (got {url[:80]!r})")
    try:
        ip = ipaddress.ip_address(u.hostname or "")
    except ValueError:
        raise DeltaRefusal("NON_LOOPBACK_PROVIDER", f"{(u.hostname or '')[:60]!r} is a host name, not a literal loopback IP (use 127.0.0.1 or [::1])") from None
    if not ip.is_loopback:
        raise DeltaRefusal("NON_LOOPBACK_PROVIDER", f"Ollama adapter only talks to loopback (got {ip})")
    return str(ip), port


def _hostport(host, port):
    return f"[{host}]:{port}" if ":" in host else f"{host}:{port}"


def parse_json_strict(raw, *, what: str = "model output", limits: dict | None = None):
    """JSON with duplicate keys refused (no last-key-wins), trailing text refused, NaN/Infinity refused, bounded depth and items."""
    L = limits or OllamaProvider.LIMITS; count = [0]

    def pairs(kv):
        keys = [k for k, _v in kv]
        if len(keys) != len(set(keys)):
            raise DeltaRefusal("UNPARSED_MODEL_OUTPUT", f"{what}: duplicate key {sorted(k for k in keys if keys.count(k) > 1)[0][:40]!r}")
        count[0] += len(kv)
        if count[0] > L["json_items"]:
            raise DeltaRefusal("UNPARSED_MODEL_OUTPUT", f"{what}: more than {L['json_items']} items")
        return dict(kv)

    def bad_const(c):
        raise DeltaRefusal("UNPARSED_MODEL_OUTPUT", f"{what}: {c} is not JSON")
    if isinstance(raw, bytes):
        try:
            raw = raw.decode("utf-8")
        except UnicodeDecodeError:
            raise DeltaRefusal("UNPARSED_MODEL_OUTPUT", f"{what}: not UTF-8") from None
    depth = 0; mx = 0; instr = False; esc = False
    for ch in raw:                                                   # bounded nesting before the recursive parser runs
        if instr:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                instr = False
            continue
        if ch == '"':
            instr = True
        elif ch in "[{":
            depth += 1; mx = max(mx, depth)
        elif ch in "]}":
            depth -= 1
    if mx > L["json_depth"]:
        raise DeltaRefusal("UNPARSED_MODEL_OUTPUT", f"{what}: nesting deeper than {L['json_depth']}")
    try:
        return json.loads(raw, object_pairs_hook=pairs, parse_constant=bad_const)
    except DeltaRefusal:
        raise
    except (ValueError, RecursionError) as exc:
        raise DeltaRefusal("UNPARSED_MODEL_OUTPUT", f"{what}: {type(exc).__name__} at {getattr(exc, 'pos', '?')}") from None


MODEL_FACT_KEYS = ("value", "quote")
MODEL_FACT_MAX = {"value": 64, "quote": 600}
MODEL_FACTS_MAX = 8


def parse_model_content(content: str) -> list:
    """The established typed proposal schema: exactly {"facts": [ {value: str, quote: str} … ]} (at most 8 facts, bounded strings).
    Any other top-level key or fact field (approval, command, destination, source id, locator, …) refuses the whole output: it is
    not acted on and not passed on. Returned candidates carry only the typed fields plus support_review_status=MODEL_EXTRACTED."""
    parsed = parse_json_strict(content)
    if not isinstance(parsed, dict) or set(parsed) != {"facts"} or not isinstance(parsed["facts"], list):
        raise DeltaRefusal("MODEL_OUTPUT_SCHEMA", "the model output must be exactly {\"facts\": [...]}; other keys are refused")
    facts = parsed["facts"]
    if len(facts) > MODEL_FACTS_MAX:
        raise DeltaRefusal("MODEL_OUTPUT_SCHEMA", f"more than {MODEL_FACTS_MAX} facts")
    out = []
    for f in facts:
        if not isinstance(f, dict) or not set(f) <= set(MODEL_FACT_KEYS) or "value" not in f:
            raise DeltaRefusal("MODEL_OUTPUT_SCHEMA", f"a fact may hold only {', '.join(MODEL_FACT_KEYS)}; unknown fields {sorted(set(f) - set(MODEL_FACT_KEYS))[:5] if isinstance(f, dict) else type(f).__name__} are refused")
        for k, v in f.items():
            if not isinstance(v, str) or len(v) > MODEL_FACT_MAX[k]:
                raise DeltaRefusal("MODEL_OUTPUT_SCHEMA", f"fact field {k} must be a string of at most {MODEL_FACT_MAX[k]} characters")
        out.append({k: f[k] for k in MODEL_FACT_KEYS if k in f} | {"support_review_status": "MODEL_EXTRACTED"})
    return out


def route_conflicts(candidates: list[dict]) -> dict:
    """Group candidates by (entity, metric, period label); disagreeing groups are CONFLICT (for review), agreeing ones are
    UNANIMOUS — which is still MODEL_EXTRACTED, not verified."""
    groups: dict = {}
    for c in candidates:
        k = (c.get("entity"), c.get("metric"), (c.get("period") or {}).get("label"))
        groups.setdefault(k, []).append(c)
    out = {"conflicts": [], "unanimous": []}
    for k, cs in groups.items():
        vals = {json.dumps(c.get("value"), sort_keys=True) for c in cs}
        (out["conflicts"] if len(vals) > 1 else out["unanimous"]).append({"key": list(k), "candidates": cs, "resolution": "REVIEW_REQUIRED", "verification": "NOT_VERIFIED"})
    return out
