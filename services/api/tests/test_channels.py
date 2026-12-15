"""Tests for channel core: pairing + routing (issue #10)."""
import tempfile
import unittest
from pathlib import Path

from aboard.channels.core import (
    CallbackEvent, IdentityStore, InboundMessage, OutboundMessage, Router,
)


def msg(text, sender="42", private=True):
    return InboundMessage(channel="telegram", sender_id=sender,
                          chat_id=sender, text=text, is_private=private)


class PairingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = IdentityStore(db_path=Path(self.tmp.name) / "aboard.db")
        self.router = Router(identities=self.store)

        @self.router.command("today")
        def today(message, argument):
            return OutboundMessage("today!")

    def tearDown(self):
        self.tmp.cleanup()

    def test_unpaired_sender_gets_no_data(self):
        self.assertIsNone(self.router.handle(msg("/today")))
        reply = self.router.handle(msg("/start"))
        self.assertIn("private", reply.text)

    def test_pairing_flow_and_single_use(self):
        code = self.store.create_pairing_code("telegram")
        reply = self.router.handle(msg(f"/start {code}"))
        self.assertIn("Paired", reply.text)
        self.assertTrue(self.store.is_owner("telegram", "42"))
        # code cannot be reused by someone else
        reply = self.router.handle(msg(f"/start {code}", sender="99"))
        self.assertIn("invalid or expired", reply.text)
        self.assertFalse(self.store.is_owner("telegram", "99"))

    def test_wrong_code_rejected(self):
        self.store.create_pairing_code("telegram")
        reply = self.router.handle(msg("/start nope-nope"))
        self.assertIn("invalid or expired", reply.text)

    def test_owner_commands_and_unknown(self):
        code = self.store.create_pairing_code("telegram")
        self.router.handle(msg(f"/start {code}"))
        self.assertEqual(self.router.handle(msg("/today")).text, "today!")
        self.assertEqual(
            self.router.handle(msg("/today@mybot")).text, "today!")
        self.assertIn("Unknown command",
                      self.router.handle(msg("/nope")).text)
        self.assertIn("agent loop",
                      self.router.handle(msg("hello there")).text)

    def test_group_messages_ignored(self):
        code = self.store.create_pairing_code("telegram")
        self.router.handle(msg(f"/start {code}"))
        self.assertIsNone(self.router.handle(msg("/today", private=False)))

    def test_callback_owner_only(self):
        seen = []

        @self.router.callback("approve")
        def approve(event):
            seen.append(event.data)
            return OutboundMessage("done")

        code = self.store.create_pairing_code("telegram")
        self.router.handle(msg(f"/start {code}"))
        stranger = CallbackEvent("telegram", "99", "99", "approve:1")
        self.assertIsNone(self.router.handle_callback(stranger))
        owner = CallbackEvent("telegram", "42", "42", "approve:1")
        self.assertEqual(self.router.handle_callback(owner).text, "done")
        self.assertEqual(seen, ["approve:1"])

    def test_reset_unpairs(self):
        code = self.store.create_pairing_code("telegram")
        self.router.handle(msg(f"/start {code}"))
        self.store.reset("telegram")
        self.assertFalse(self.store.is_owner("telegram", "42"))


if __name__ == "__main__":
    unittest.main()
