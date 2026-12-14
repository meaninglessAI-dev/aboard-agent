"""Unit tests for Calendar sync with a fake Google API transport."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aboard.connectors.google import calendar as cal


def fake_event(event_id: str, summary: str, start: str) -> dict:
    return {
        "id": event_id, "summary": summary, "status": "confirmed",
        "start": {"dateTime": start},
        "end": {"dateTime": start},
        "updated": "2026-12-14T00:00:00Z",
    }


class CalendarSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = cal.EventStore(db_path=Path(self.tmp.name) / "test.db")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_full_then_incremental_sync(self) -> None:
        pages = [
            {"items": [fake_event("1", "Standup", "2026-12-15T09:00:00+00:00")],
             "nextSyncToken": "tok1"},
            {"items": [fake_event("2", "Lunch", "2026-12-15T12:00:00+00:00")],
             "nextSyncToken": "tok2"},
        ]
        with patch.object(cal, "_list_events_page", side_effect=pages):
            self.assertEqual(cal.sync_calendar("token", self.store, "primary"), 1)
            self.assertEqual(self.store.get_sync_token("primary"), "tok1")
            self.assertEqual(cal.sync_calendar("token", self.store, "primary"), 1)
            self.assertEqual(self.store.get_sync_token("primary"), "tok2")
        events = self.store.events_between(
            "2026-12-15T00:00:00+00:00", "2026-12-16T00:00:00+00:00")
        self.assertEqual([e["summary"] for e in events], ["Standup", "Lunch"])

    def test_cancelled_event_is_removed(self) -> None:
        self.store.upsert_event(
            "primary", fake_event("1", "Gone", "2026-12-15T09:00:00+00:00"))
        cancelled = fake_event("1", "Gone", "2026-12-15T09:00:00+00:00")
        cancelled["status"] = "cancelled"
        self.store.upsert_event("primary", cancelled)
        self.assertEqual(self.store.events_between(
            "2026-12-15T00:00:00+00:00", "2026-12-16T00:00:00+00:00"), [])

    def test_expired_sync_token_triggers_full_resync(self) -> None:
        self.store.set_sync_token("primary", "stale")
        self.store.upsert_event(
            "primary", fake_event("old", "Old", "2026-12-15T09:00:00+00:00"))
        responses = [
            cal.SyncTokenExpired("gone"),
            {"items": [fake_event("new", "New", "2026-12-15T10:00:00+00:00")],
             "nextSyncToken": "fresh"},
        ]
        with patch.object(cal, "_list_events_page", side_effect=responses):
            self.assertEqual(cal.sync_calendar("token", self.store, "primary"), 1)
        events = self.store.events_between(
            "2026-12-15T00:00:00+00:00", "2026-12-16T00:00:00+00:00")
        self.assertEqual([e["summary"] for e in events], ["New"])
        self.assertEqual(self.store.get_sync_token("primary"), "fresh")


if __name__ == "__main__":
    unittest.main()
