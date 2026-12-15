"""Tests for Telegram commands (issue #12), demo mode."""
import os
import tempfile
import unittest
from unittest.mock import patch

from aboard.channels.core import IdentityStore, InboundMessage
from aboard.channels.router import build_router
from aboard.core.approvals import ApprovalStore


def msg(text, sender="42"):
    return InboundMessage(channel="telegram", sender_id=sender,
                          chat_id=sender, text=text)


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "ABOARD_HOME": self.tmp.name, "ABOARD_DEMO_DATA": "1",
            "ABOARD_TIMEZONE": "Asia/Shanghai"})
        self.env.start()
        self.router = build_router()
        store = IdentityStore()
        code = store.create_pairing_code("telegram")
        self.router.handle(msg(f"/start {code}"))

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_today_demo(self):
        reply = self.router.handle(msg("/today"))
        self.assertIn("Today", reply.text)
        self.assertIn("09:00", reply.text)

    def test_inbox_demo(self):
        reply = self.router.handle(msg("/inbox"))
        self.assertIn("Inbox highlights", reply.text)
        self.assertIn("unread", reply.text)

    def test_briefing_demo(self):
        reply = self.router.handle(msg("/briefing"))
        self.assertIn("Morning briefing", reply.text)
        self.assertIn("Needs attention", reply.text)

    def test_approvals_empty_and_pending(self):
        self.assertIn("Nothing waiting",
                      self.router.handle(msg("/approvals")).text)
        ApprovalStore().create("gmail.send", {
            "to": "a@b.c", "subject": "Hi", "body": "x"})
        reply = self.router.handle(msg("/approvals"))
        self.assertIn("1 pending", reply.text)
        self.assertIn("a@b.c", reply.text)

    def test_non_owner_ignored(self):
        self.assertIsNone(self.router.handle(msg("/today", sender="99")))


if __name__ == "__main__":
    unittest.main()
