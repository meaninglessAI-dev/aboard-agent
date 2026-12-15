"""Interactive connect flow: local redirect server + browser consent."""
from __future__ import annotations

import http.server
import os
import threading
import urllib.parse
import webbrowser

from aboard.connectors.google import oauth
from aboard.connectors.google.store import TokenStore


class _CallbackHandler(http.server.BaseHTTPRequestHandler):
    result: dict = {}

    def do_GET(self) -> None:  # noqa: N802 (stdlib name)
        parsed = urllib.parse.urlparse(self.path)
        params = dict(urllib.parse.parse_qsl(parsed.query))
        _CallbackHandler.result = params
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(
            b"<h1>Aboard Agent</h1><p>Google connection received. "
            b"You can close this tab and return to the terminal.</p>"
        )

    def log_message(self, *args) -> None:  # silence stdlib logging
        pass


def client_credentials() -> tuple[str, str]:
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        raise oauth.OAuthError(
            "GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET are not set.",
            hint="Follow docs/google-setup.md, then export both variables.",
        )
    return client_id, client_secret


def connect(port: int = 8765, open_browser: bool = True,
            write: bool = False) -> dict:
    """Run the full consent flow and persist encrypted tokens."""
    client_id, client_secret = client_credentials()
    redirect_uri = f"http://localhost:{port}/oauth/callback"
    request = oauth.build_auth_request(client_id, redirect_uri, write=write)

    server = http.server.HTTPServer(("127.0.0.1", port), _CallbackHandler)
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    print("Open this URL to connect Google:")
    print(request.url)
    if open_browser:
        webbrowser.open(request.url)
    thread.join(timeout=300)
    server.server_close()

    params = _CallbackHandler.result
    if params.get("state") != request.state:
        raise oauth.OAuthError("OAuth state mismatch; aborting for safety.")
    if "error" in params:
        raise oauth.OAuthError(f"Google consent failed: {params['error']}")
    code = params.get("code")
    if not code:
        raise oauth.OAuthError("No authorization code received (timed out?).")

    tokens = oauth.exchange_code(
        client_id, client_secret, code, redirect_uri, request.code_verifier
    )
    import time

    tokens["obtained_at"] = int(time.time())
    tokens["write_scopes"] = write
    TokenStore().save(tokens)
    return tokens
