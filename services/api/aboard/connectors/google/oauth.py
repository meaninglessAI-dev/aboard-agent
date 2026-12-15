"""Google OAuth 2.0 (bring your own credentials).

Each self-hoster creates their own Google Cloud project and OAuth client.
That keeps Aboard out of Google's restricted-scope verification/CASA
process for shared hosted apps, and matches the product promise:
your data, your keys, no middleman.

Flow: authorization code + PKCE, offline access for a refresh token,
least-privilege read-only scopes in v0.2 phase A.
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import urllib.parse
import urllib.request
from dataclasses import dataclass

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"

# Phase A: read-only.
READ_SCOPES = [
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/gmail.readonly",
    "openid",
    "email",
]
# Phase B: approval-gated writes. Requested only when the owner opts in
# with `aboard connectors connect google --write`. Never full mailbox.
WRITE_SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.send",
]
SCOPES = READ_SCOPES


def scopes_for(write: bool = False) -> list[str]:
    return READ_SCOPES + WRITE_SCOPES if write else list(READ_SCOPES)


class OAuthError(Exception):
    """OAuth failure with a user-facing hint where we have one."""

    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.hint = hint


def make_pkce_pair() -> tuple[str, str]:
    """Return (code_verifier, code_challenge) for PKCE S256."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


@dataclass
class AuthRequest:
    url: str
    state: str
    code_verifier: str


def build_auth_request(client_id: str, redirect_uri: str,
                       write: bool = False) -> AuthRequest:
    verifier, challenge = make_pkce_pair()
    state = secrets.token_urlsafe(32)
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(scopes_for(write)),
        "access_type": "offline",
        # Force consent so Google re-issues a refresh token on reconnect.
        "prompt": "consent",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    return AuthRequest(
        url=f"{AUTH_URL}?{urllib.parse.urlencode(params)}",
        state=state,
        code_verifier=verifier,
    )


def _post_form(url: str, data: dict[str, str]) -> dict:
    body = urllib.parse.urlencode(data).encode("utf-8")
    request = urllib.request.Request(
        url, data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode("utf-8", errors="replace")
        try:
            error = json.loads(payload).get("error", payload)
        except json.JSONDecodeError:
            error = payload
        if error == "invalid_grant":
            raise OAuthError(
                "Google rejected the token (invalid_grant).",
                hint=(
                    "The refresh token expired or was revoked. Common cause: "
                    "the Google app was still in Testing mode when you "
                    "connected (7-day refresh tokens). Publish your app to "
                    "'In production' in Google Cloud, then run "
                    "`aboard connectors connect google` again."
                ),
            ) from exc
        raise OAuthError(f"Google token request failed: {error}") from exc


def exchange_code(
    client_id: str, client_secret: str, code: str,
    redirect_uri: str, code_verifier: str,
) -> dict:
    """Exchange an authorization code for access + refresh tokens."""
    tokens = _post_form(TOKEN_URL, {
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": code_verifier,
    })
    if "refresh_token" not in tokens:
        raise OAuthError(
            "Google did not return a refresh token.",
            hint="Revoke Aboard's access in your Google account, then reconnect.",
        )
    return tokens


def refresh_access_token(
    client_id: str, client_secret: str, refresh_token: str,
) -> dict:
    """Mint a fresh access token from a stored refresh token."""
    return _post_form(TOKEN_URL, {
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    })
