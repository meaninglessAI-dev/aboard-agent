"""Tests for the approval queue and gated write tools (issue #9)."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aboard.core import approvals
from aboard.core.tools import call_tool


class ApprovalFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "ABOARD_HOME": self.tmp.name, "ABOARD_DEMO_DATA": "1"})
        self.env.start()
        self.store = approvals.ApprovalStore(
            db_path=Path(self.tmp.name) / "aboard.db")

    def tearDown(self) -> None:
        self.env.stop()
        self.tmp.cleanup()

    def test_send_queues_then_approve_executes_once(self) -> None:
        result = call_tool("gmail.send", {
            "to": "friend@example.com", "subject": "Hi", "body": "Hello"})
        self.assertEqual(result["status"], "approval_pending")
        pending = self.store.list()
        self.assertEqual(len(pending), 1)
        self.assertIn("friend@example.com", pending[0]["description"])
        decided = approvals.approve(result["approval_id"], store=self.store)
        self.assertEqual(decided["status"], "approved")
        self.assertIn("demo", decided["result"])
        with self.assertRaises(approvals.ApprovalError):
            approvals.approve(result["approval_id"], store=self.store)

    def test_reject_never_executes(self) -> None:
        result = call_tool("calendar.create_event", {
            "summary": "Dentist", "start": "2026-12-16T10:00:00",
            "end": "2026-12-16T11:00:00"})
        decided = approvals.reject(result["approval_id"], store=self.store)
        self.assertEqual(decided["status"], "rejected")
        self.assertEqual(self.store.list(), [])

    def test_draft_description(self) -> None:
        text = approvals.describe("gmail.create_draft", {
            "to": "a@b.c", "subject": "Report", "body": "..."})
        self.assertIn("draft", text)
        self.assertIn("Report", text)


if __name__ == "__main__":
    unittest.main()
