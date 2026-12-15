"""Tests for briefing delivery to Telegram (issue #14)."""
import os
import tempfile
import unittest
from unittest.mock import patch

from aboard.channels.core import IdentityStore
from aboard.channels.notify import deliver_briefing
from aboard.channels.telegram import TelegramClient
from aboard.scheduler.runner import _run_daily_briefing

BRIEFING = {"id": 1, "date": "2026-12-15",
            "title": "Morning briefing — Tuesday 15 December",
            "body": "Today\n- 09:00 standup"}


class BriefingDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "ABOARD_HOME": self.tmp.name, "ABOARD_DEMO_DATA": "1"})
        self.env.start()
        store = IdentityStore()
        code = store.create_pairing_code("telegram")
        store.redeem_pairing_code("telegram", code, "42", "42", "Owner")
        self.calls = []

        def transport(method, payload):
            self.calls.append((method, payload))
            return {"ok": True, "result": {}}

        self.client = TelegramClient("token", transport=transport)

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_delivers_to_owner(self):
        self.assertTrue(deliver_briefing(BRIEFING, client=self.client))
        method, payload = self.calls[0]
        self.assertEqual(payload["chat_id"], "42")
        self.assertIn("Morning briefing", payload["text"])

    def test_opt_out_sends_nothing(self):
        with patch.dict(os.environ, {"ABOARD_TELEGRAM_BRIEFING": "0"}):
            self.assertFalse(deliver_briefing(BRIEFING, client=self.client))
        self.assertEqual(self.calls, [])

    def test_unpaired_owner_no_delivery_no_error(self):
        IdentityStore().reset("telegram")
        self.assertFalse(deliver_briefing(BRIEFING, client=self.client))

    def test_scheduler_job_survives_no_telegram(self):
        # No token configured: briefing still generates, job succeeds.
        result = _run_daily_briefing()
        self.assertIn("briefing #", result)
        self.assertNotIn("delivered", result)


if __name__ == "__main__":
    unittest.main()
