#!/usr/bin/env python3
"""IMDS Relay Router — proxies az login --identity token requests to Azure Relay."""

import base64
import hashlib
import hmac
import http.client
import json
import os
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

LISTEN_PORT = int(os.environ.get("IMDS_ROUTER_PORT", "8080"))
RELAY_TEMPORARY_SAS_URL = os.environ.get("IMDS_RELAY_TEMPORARY_SAS_URL", "")
RELAY_URL = os.environ.get("IMDS_RELAY_URL", "")
RELAY_SENDER_KEY = os.environ.get("IMDS_RELAY_SENDER_KEY", "")
RELAY_KEY_NAME = os.environ.get("IMDS_RELAY_KEY_NAME", "Send")
IDENTITY_HEADER_VALUE = os.environ.get("IDENTITY_HEADER", "local-dev-secret")
TOKEN_MAX_ATTEMPTS = int(os.environ.get("IMDS_TOKEN_MAX_ATTEMPTS", "3"))
TOKEN_EXPIRY_SKEW_SEC = int(os.environ.get("IMDS_TOKEN_EXPIRY_SKEW_SEC", "300"))


def _relay_sas_uri(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    path = parsed.path.rstrip("/").removesuffix("/token")
    return f"http://{parsed.hostname}{path}"


def _generate_sas_token(uri: str, key: str, key_name: str, expiry_seconds: int = 3600) -> str:
    expiry = int(time.time()) + expiry_seconds
    sts = f"{urllib.parse.quote(uri, safe='')}\n{expiry}"
    sig = hmac.new(key.encode(), sts.encode(), hashlib.sha256).digest()
    sig_b64 = urllib.parse.quote(base64.b64encode(sig).decode(), safe="")
    return f"SharedAccessSignature sr={urllib.parse.quote(uri, safe='')}&sig={sig_b64}&se={expiry}&skn={key_name}"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_RELAY = urllib.request.build_opener(NoRedirect)


def _relay_request(resource, client_id):
    params = {"resource": resource}
    if client_id:
        params["client_id"] = client_id
    query = urllib.parse.urlencode(params)
    if RELAY_TEMPORARY_SAS_URL:
        url = urllib.parse.urlsplit(RELAY_TEMPORARY_SAS_URL)
        fields = urllib.parse.parse_qs(url.query, keep_blank_values=True)
        tokens = fields.get("sb-hc-token", [])
        if (url.scheme != "https" or not url.hostname or url.username is not None or url.fragment
                or len(tokens) != 1 or not tokens[0] or {"resource", "client_id"} & fields.keys()):
            raise ValueError("Invalid temporary relay URL")
        path = url.path.rstrip("/")
        if not path.endswith("/token"):
            path += "/token"
        # The sender query is already signed and escaped. Append, never re-encode it.
        return urllib.request.Request(url._replace(path=path, query=f"{url.query}&{query}").geturl())

    if os.environ.get("GITHUB_ACTIONS") == "true" or not (RELAY_URL and RELAY_SENDER_KEY):
        raise ValueError("Missing relay configuration")
    sas = _generate_sas_token(_relay_sas_uri(RELAY_URL), RELAY_SENDER_KEY, RELAY_KEY_NAME)
    return urllib.request.Request(f"{RELAY_URL}?{query}", headers={"ServiceBusAuthorization": sas})


class TokenCache:
    """Route-/scope-aware token cache.

    Keyed by resource (+ client_id), so different scopes never share an entry. A
    token within ``skew_sec`` of expiry is treated as stale so callers refetch
    ahead of expiry rather than serving a token about to expire.
    """

    def __init__(self, skew_sec, now=lambda: int(time.time())):
        self._entries = {}
        self._skew_sec = skew_sec
        self._now = now
        self._lock = threading.Lock()

    def is_fresh(self, entry):
        return entry["expires_on"] - self._now() > self._skew_sec

    def get(self, key):
        with self._lock:
            hit = self._entries.get(key)
            if hit is None:
                return None
            if self.is_fresh(hit):
                return hit
            del self._entries[key]
            return None

    def set(self, key, entry):
        with self._lock:
            self._entries[key] = entry


def _parse_expires_on(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


_CACHE = TokenCache(TOKEN_EXPIRY_SKEW_SEC)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        # BaseHTTPRequestHandler includes the raw request target in its access log.
        pass

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)

        if parsed.path == "/healthz":
            return self._json(200, {"Healthy": True})
        if parsed.path in ("/metadata/identity/oauth2/token", "/token"):
            return self._handle_token(parsed)
        if parsed.path.startswith("/metadata/instance"):
            return self._json(200, {"compute": {"subscriptionId": os.environ.get("IMDS_SUBSCRIPTION_ID", "00000000-0000-0000-0000-000000000000"), "resourceGroupName": "github-actions", "name": "github-runner"}})
        self._json(404, {"error": "Not found"})

    def _handle_token(self, parsed):
        if not IDENTITY_HEADER_VALUE or not hmac.compare_digest(self.headers.get("X-IDENTITY-HEADER", "").encode(), IDENTITY_HEADER_VALUE.encode()):
            return self._json(403, {"error": "Invalid X-IDENTITY-HEADER"})

        qs = urllib.parse.parse_qs(parsed.query)
        resource = qs.get("resource", ["https://management.azure.com/"])[0]

        client_id = qs.get("client_id", [None])[0]
        cache_key = (resource, client_id)
        cached = _CACHE.get(cache_key)
        if cached:
            return self._json(200, {"access_token": cached["access_token"], "expires_on": str(cached["expires_on"]), "resource": resource, "token_type": "Bearer"})

        last_error = "unknown error"
        for attempt in range(1, TOKEN_MAX_ATTEMPTS + 1):
            try:
                req = _relay_request(resource, client_id)
                with _RELAY.open(req, timeout=30) as resp:
                    body = json.loads(resp.read().decode())
                access_token = body.get("access_token") if isinstance(body, dict) else None
                if isinstance(access_token, str) and access_token:
                    expires_on = _parse_expires_on(body.get("expires_on"))
                    if expires_on is not None:
                        _CACHE.set(cache_key, {"access_token": access_token, "expires_on": expires_on})
                    return self._json(200, {"access_token": access_token, "expires_on": str(body.get("expires_on", "")), "resource": resource, "token_type": "Bearer"})
                last_error = "relay returned empty access_token"
            except urllib.error.HTTPError as e:
                e.close()
                last_error = f"Relay HTTP {e.code}"
                if 300 <= e.code < 500 and e.code != 429:
                    break
            except (OSError, ValueError, http.client.HTTPException):
                last_error = "Invalid relay configuration, connection or response"

            if attempt < TOKEN_MAX_ATTEMPTS:
                time.sleep(min(2**attempt, 10))

        print(f"[imds-router] Token request failed: {last_error}", flush=True)
        self._json(502, {"error": "Relay token request failed", "detail": last_error})

    def _json(self, status: int, body: dict):
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == "__main__":
    try:
        _relay_request("https://management.azure.com/", None)
    except ValueError:
        raise SystemExit("Missing or invalid relay configuration") from None
    server = HTTPServer(("127.0.0.1", LISTEN_PORT), Handler)
    print(f"[imds-router] Listening on 127.0.0.1:{LISTEN_PORT}", flush=True)
    server.serve_forever()
