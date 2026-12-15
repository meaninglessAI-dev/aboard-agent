"""Unit tests for Gmail metadata sync with a fake transport."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aboard.connectors.google import gmail


def fake_message(message_id: str, subject: str, labels: list[str]) -> dict:
    return {
        "id": message_id, "threadId": f"t-{message_id}",
        "labelIds": labels, "snippet": f"snippet {subject}",
        "internalDate": "1765684800000",
        "payload": {"headers": [
            {"name": "Subject", "value": subject},
            {"name": "From", "value": "sender@example.com"},
            {"name": "Date", "value": "Mon, 15 Dec 2026 09:00:00 +0000"},
        ]},
    }


class GmailSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = gmail.MessageStore(db_path=Path(self.tmp.name) / "test.db")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_full_sync_stores_metadata_and_history(self) -> None:
        def fake_get(url: str, token: str) -> dict:
            if url.endswith("/profile"):
                return {"historyId": "100"}
            if "/messages?" in url:
                return {"messages": [{"id": "1"}, {"id": "2"}]}
            if "/messages/1?" in url:
                return fake_message("1", "Important thing", ["INBOX", "UNREAD", "IMPORTANT"])
            return fake_message("2", "Newsletter", ["INBOX"])

        with patch.object(gmail, "_get_json", side_effect=fake_get):
            self.assertEqual(gmail._full_sync("token", self.store, 100), 2)
        self.assertEqual(self.store.get_history_id(), "100")
        highlights = self.store.highlights()
        self.assertEqual(highlights[0]["subject"], "Important thing")
        self.assertEqual(highlights[0]["unread"], 1)

    def test_incremental_sync_adds_and_deletes(self) -> None:
        self.store.set_history_id("100")
        self.store.upsert_message(fake_message("old", "Old", ["INBOX"]))

        def fake_get(url: str, token: str) -> dict:
            if "/history?" in url:
                return {
                    "historyId": "105",
                    "history": [{
                        "messagesAdded": [{"message": {"id": "new"}}],
                        "messagesDeleted": [{"message": {"id": "old"}}],
                    }],
                }
            return fake_message("new", "New mail", ["INBOX", "UNREAD"])

        with patch.object(gmail, "_get_json", side_effect=fake_get):
            self.assertEqual(gmail._incremental_sync("token", self.store), 2)
        self.assertEqual(self.store.get_history_id(), "105")
        subjects = [m["subject"] for m in self.store.recent()]
        self.assertEqual(subjects, ["New mail"])


if __name__ == "__main__":
    unittest.main()


class GmailStatusTests(unittest.TestCase):
    def test_demo_messages_shape(self) -> None:
        messages = gmail.demo_messages(now_ms=1_800_000_000_000)
        self.assertEqual(len(messages), 4)
        self.assertEqual(messages[0]["unread"], 1)
        self.assertTrue(messages[0]["subject"].startswith("Demo:"))

    def test_status_demo_env(self) -> None:
        import os
        from unittest.mock import patch as mock_patch

        with mock_patch.dict(os.environ, {"ABOARD_DEMO_DATA": "1"}):
            self.assertEqual(gmail.gmail_status(), "demo")
