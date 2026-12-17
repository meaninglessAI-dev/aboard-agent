"""Tests for the Telegram client (issue #11), fake transport only."""
import tempfile
import unittest
from pathlib import Path

from aboard.channels.core import IdentityStore, OutboundMessage, Button, Router
from aboard.channels.telegram import (
    OffsetStore, TelegramClient, TelegramConflict, TelegramError,
    TelegramRateLimited, process_updates, split_message,
)


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, method, payload):
        self.calls.append((method, payload))
        return self.responses.pop(0)


def ok(result):
    return {"ok": True, "result": result}


class ClientTests(unittest.TestCase):
    def test_split_message(self):
        self.assertEqual(split_message("hi"), ["hi"])
        long_text = "\n".join(["x" * 100] * 100)
        chunks = split_message(long_text)
        self.assertTrue(all(len(c) <= 4096 for c in chunks))
        self.assertEqual("".join(chunks).replace("\n", ""),
                         long_text.replace("\n", ""))

    def test_send_with_buttons_on_last_chunk(self):
        transport = FakeTransport([ok({}), ok({})])
        client = TelegramClient("token", transport=transport)
        message = OutboundMessage(
            "y" * 5000, buttons=[[Button("Approve", "approve:1")]])
        client.send_message("42", message)
        self.assertEqual(len(transport.calls), 2)
        self.assertNotIn("reply_markup", transport.calls[0][1])
        markup = transport.calls[1][1]["reply_markup"]
        self.assertEqual(
            markup["inline_keyboard"][0][0]["callback_data"], "approve:1")

    def test_conflict_and_rate_limit(self):
        client = TelegramClient("token", transport=FakeTransport([
            {"ok": False, "error_code": 409,
             "description": "terminated by other getUpdates"}]))
        with self.assertRaises(TelegramConflict):
            client.get_updates(None)
        client = TelegramClient("token", transport=FakeTransport([
            {"ok": False, "error_code": 429, "description": "slow down",
             "parameters": {"retry_after": 7}}]))
        with self.assertRaises(TelegramRateLimited) as caught:
            client.get_updates(None)
        self.assertEqual(caught.exception.retry_after, 7)

    def test_token_never_in_errors(self):
        client = TelegramClient("SECRET-TOKEN", transport=FakeTransport([
            {"ok": False, "error_code": 401, "description": "Unauthorized"}]))
        with self.assertRaises(TelegramError) as caught:
            client.get_me()
        self.assertNotIn("SECRET-TOKEN", str(caught.exception))


class ProcessUpdatesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = IdentityStore(db_path=Path(self.tmp.name) / "aboard.db")
        self.router = Router(identities=self.store)

        @self.router.command("today")
        def today(message, argument):
            return OutboundMessage("today!")

    def tearDown(self):
        self.tmp.cleanup()

    def update(self, update_id, text, sender=42, chat_type="private"):
        return {"update_id": update_id, "message": {
            "from": {"id": sender, "first_name": "Owner"},
            "chat": {"id": sender, "type": chat_type}, "text": text}}

    def test_pair_then_command_and_offset(self):
        code = self.store.create_pairing_code("telegram")
        transport = FakeTransport([ok({}), ok({})])
        client = TelegramClient("token", transport=transport)
        offset = process_updates(
            [self.update(10, f"/start {code}"), self.update(11, "/today")],
            client, self.router)
        self.assertEqual(offset, 12)
        sent = [payload["text"] for _, payload in transport.calls]
        self.assertIn("Paired", sent[0])
        self.assertEqual(sent[1], "today!")

    def test_offset_store_round_trip(self):
        offsets = OffsetStore(db_path=Path(self.tmp.name) / "aboard.db")
        self.assertIsNone(offsets.get())
        offsets.set(123)
        self.assertEqual(offsets.get(), 123)


if __name__ == "__main__":
    unittest.main()


def test_webhook_client_calls():
    from aboard.channels.telegram import TelegramClient

    calls = []

    def transport(method, payload):
        calls.append((method, payload))
        return {"ok": True, "result": True}

    client = TelegramClient("token", transport=transport)
    client.set_webhook("https://example.com/api/telegram/webhook", "s3cret")
    client.delete_webhook()
    assert calls[0][0] == "setWebhook"
    assert calls[0][1]["secret_token"] == "s3cret"
    assert calls[1][0] == "deleteWebhook"
