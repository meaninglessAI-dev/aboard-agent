"""Timezone tests: UTC normalisation and local-day "today" (issue #3)."""
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from aboard.connectors.google import calendar as cal

SHANGHAI = ZoneInfo("Asia/Shanghai")
NEW_YORK = ZoneInfo("America/New_York")


def timed(event_id: str, summary: str, start: str, end: str) -> dict:
    return {
        "id": event_id, "summary": summary, "status": "confirmed",
        "start": {"dateTime": start}, "end": {"dateTime": end},
    }


class TimezoneTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = cal.EventStore(db_path=Path(self.tmp.name) / "test.db")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_event_times_normalised_to_utc(self) -> None:
        self.store.upsert_event("primary", timed(
            "1", "Early", "2026-12-15T07:30:00+08:00",
            "2026-12-15T08:00:00+08:00"))
        events = self.store.events_between(
            "2026-12-14T00:00:00+00:00", "2026-12-16T00:00:00+00:00")
        self.assertEqual(events[0]["start_utc"], "2026-12-14T23:30:00+00:00")

    def test_today_uses_local_day_in_shanghai(self) -> None:
        # 07:30 Shanghai on Dec 15 is 23:30 UTC on Dec 14: it belongs to
        # Dec 15 locally and must not vanish (the original bug).
        self.store.upsert_event("primary", timed(
            "early", "Early", "2026-12-15T07:30:00+08:00",
            "2026-12-15T08:00:00+08:00"))
        self.store.upsert_event("primary", timed(
            "tomorrow", "Tomorrow", "2026-12-16T07:30:00+08:00",
            "2026-12-16T08:00:00+08:00"))
        now = datetime(2026, 12, 15, 1, 0, tzinfo=timezone.utc)  # 09:00 CST
        events = self.store.events_today(now=now, tz=SHANGHAI)
        self.assertEqual([e["summary"] for e in events], ["Early"])

    def test_today_uses_local_day_in_new_york(self) -> None:
        # 20:00 New York Dec 14 is 01:00 UTC Dec 15.
        self.store.upsert_event("primary", timed(
            "evening", "Evening", "2026-12-14T20:00:00-05:00",
            "2026-12-14T21:00:00-05:00"))
        now = datetime(2026, 12, 15, 2, 0, tzinfo=timezone.utc)  # 21:00 EST Dec 14
        events = self.store.events_today(now=now, tz=NEW_YORK)
        self.assertEqual([e["summary"] for e in events], ["Evening"])

    def test_all_day_event_matches_local_date(self) -> None:
        self.store.upsert_event("primary", {
            "id": "allday", "summary": "Holiday", "status": "confirmed",
            "start": {"date": "2026-12-15"}, "end": {"date": "2026-12-16"},
        })
        now = datetime(2026, 12, 15, 1, 0, tzinfo=timezone.utc)
        events = self.store.events_today(now=now, tz=SHANGHAI)
        self.assertEqual([e["summary"] for e in events], ["Holiday"])
        self.assertEqual(events[0]["start_utc"], "2026-12-15")

    def test_demo_events_are_today_local(self) -> None:
        now = datetime(2026, 12, 15, 1, 0, tzinfo=timezone.utc)
        events = cal.demo_events_today(now=now, tz=SHANGHAI)
        self.assertTrue(any(e["all_day"] for e in events))
        standup = next(e for e in events if "standup" in e["summary"])
        local = datetime.fromisoformat(standup["start_utc"]).astimezone(SHANGHAI)
        self.assertEqual((local.day, local.hour), (15, 9))


if __name__ == "__main__":
    unittest.main()
