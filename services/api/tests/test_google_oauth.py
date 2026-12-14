"""Unit tests for Google OAuth helpers and the encrypted token store."""
import base64
import hashlib
import tempfile
import unittest
import urllib.parse
from pathlib import Path

from aboard.connectors.google import oauth
from aboard.connectors.google.store import TokenStore


class PkceTests(unittest.TestCase):
    def test_challenge_is_s256_of_verifier(self) -> None:
        verifier, challenge = oauth.make_pkce_pair()
        expected = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode("ascii")).digest()
        ).rstrip(b"=").decode("ascii")
        self.assertEqual(challenge, expected)

    def test_auth_request_params(self) -> None:
        request = oauth.build_auth_request("cid", "http://localhost:8765/oauth/callback")
        params = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(request.url).query))
        self.assertEqual(params["client_id"], "cid")
        self.assertEqual(params["access_type"], "offline")
        self.assertEqual(params["code_challenge_method"], "S256")
        self.assertIn("calendar.readonly", params["scope"])
        self.assertIn("gmail.readonly", params["scope"])
        self.assertNotIn("mail.google.com", params["scope"])
        self.assertEqual(params["state"], request.state)


class TokenStoreTests(unittest.TestCase):
    def test_roundtrip_and_encryption_at_rest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = TokenStore(home=Path(tmp))
            self.assertFalse(store.connected)
            store.save({"refresh_token": "secret-refresh", "access_token": "a"})
            self.assertTrue(store.connected)
            self.assertEqual(store.load()["refresh_token"], "secret-refresh")
            # Ciphertext on disk must not contain the plaintext token.
            self.assertNotIn(b"secret-refresh", store.token_path.read_bytes())
            self.assertTrue(store.clear())
            self.assertFalse(store.connected)


if __name__ == "__main__":
    unittest.main()
