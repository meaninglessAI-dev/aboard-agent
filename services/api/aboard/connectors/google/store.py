"""Encrypted-at-rest storage for Google OAuth tokens.

Tokens live under ``$ABOARD_HOME`` (default ``~/.aboard``) encrypted with
a Fernet key. The key comes from ``$ABOARD_SECRET_KEY`` if set, otherwise
a generated key file with 0600 permissions next to the token file.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken


def aboard_home() -> Path:
    return Path(os.environ.get("ABOARD_HOME", Path.home() / ".aboard"))


class TokenStore:
    def __init__(self, home: Path | None = None) -> None:
        self.home = home or aboard_home()
        self.token_path = self.home / "google_tokens.enc"
        self.key_path = self.home / "secret.key"

    def _fernet(self) -> Fernet:
        env_key = os.environ.get("ABOARD_SECRET_KEY")
        if env_key:
            return Fernet(env_key.encode("utf-8"))
        self.home.mkdir(parents=True, exist_ok=True)
        if not self.key_path.exists():
            self.key_path.write_bytes(Fernet.generate_key())
            self.key_path.chmod(0o600)
        return Fernet(self.key_path.read_bytes().strip())

    def save(self, tokens: dict) -> None:
        self.home.mkdir(parents=True, exist_ok=True)
        encrypted = self._fernet().encrypt(json.dumps(tokens).encode("utf-8"))
        self.token_path.write_bytes(encrypted)
        self.token_path.chmod(0o600)

    def load(self) -> dict | None:
        if not self.token_path.exists():
            return None
        try:
            decrypted = self._fernet().decrypt(self.token_path.read_bytes())
        except InvalidToken:
            return None
        return json.loads(decrypted.decode("utf-8"))

    def clear(self) -> bool:
        if self.token_path.exists():
            self.token_path.unlink()
            return True
        return False

    @property
    def connected(self) -> bool:
        tokens = self.load()
        return bool(tokens and tokens.get("refresh_token"))
