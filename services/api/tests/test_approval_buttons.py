"""Tests for approvals over Telegram (issue #13), demo mode."""
import os
import tempfile
import unittest
from unittest.mock import patch

from aboard.channels.core import CallbackEvent, IdentityStore, InboundMessage
from aboard.channels.notify import notify_approval
from aboard.channels.router import build_router
from aboard.channels.telegram import TelegramClient
from aboard.core.approvals import ApprovalStore
from aboard.core.tools import call_tool


def msg(text, sender="42"):
    return InboundMessage(channel="telegram", sender_id=sender,
                          chat_id=sender, text=text)


class ApprovalButtonTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "ABOARD_HOME": self.tmp.name, "ABOARD_DEMO_DATA": "1"})
        self.env.start()
        self.router = build_router()
        code = IdentityStore().create_pairing_code("telegram")
        self.router.handle(msg(f"/start {code}"))

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def queue(self):
        return call_tool("gmail.send", {
            "to": "a@b.c", "subject": "Hi", "body": "x"})

    def test_approvals_command_has_buttons(self):
        self.queue()
        reply = self.router.handle(msg("/approvals"))
        self.assertIn("1 pending", reply.text)
        datas = [b.callback_data for row in reply.buttons for b in row]
        self.assertEqual(datas, ["approve:1", "reject:1"])

    def test_approve_callback_executes_once(self):
        self.queue()
        event = CallbackEvent("telegram", "42", "42", "approve:1")
        reply = self.router.handle_callback(event)
        self.assertIn("Approved and executed", reply.text)
        again = self.router.handle_callback(event)
        self.assertIn("already approved", again.text)

    def test_reject_callback_never_executes(self):
        self.queue()
        event = CallbackEvent("telegram", "42", "42", "reject:1")
        reply = self.router.handle_callback(event)
        self.assertIn("Rejected", reply.text)
        self.assertEqual(ApprovalStore().list(), [])

    def test_stranger_callback_ignored(self):
        self.queue()
        event = CallbackEvent("telegram", "99", "99", "approve:1")
        self.assertIsNone(self.router.handle_callback(event))
        self.assertEqual(len(ApprovalStore().list()), 1)

    def test_notify_pushes_to_owner(self):
        calls = []

        def transport(method, payload):
            calls.append((method, payload))
            return {"ok": True, "result": {}}

        approval = ApprovalStore().create("gmail.send", {
            "to": "a@b.c", "subject": "Hi", "body": "x"})
        client = TelegramClient("token", transport=transport)
        self.assertTrue(notify_approval(approval, client=client))
        method, payload = calls[0]
        self.assertEqual(method, "sendMessage")
        self.assertEqual(payload["chat_id"], "42")
        markup = payload["reply_markup"]["inline_keyboard"][0]
        self.assertEqual(markup[0]["callback_data"], "approve:1")


if __name__ == "__main__":
    unittest.main()
