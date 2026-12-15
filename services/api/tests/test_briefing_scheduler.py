"""Tests for the daily briefing and scheduler runner (issue #7)."""
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from aboard.core import briefing as briefing_module
from aboard.scheduler import Job
from aboard.scheduler import runner

SHANGHAI = ZoneInfo("Asia/Shanghai")


class BriefingTests(unittest.TestCase):
    def test_demo_briefing_content_and_store(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(os.environ, {"ABOARD_DEMO_DATA": "1",
                                        "ABOARD_TIMEZONE": "Asia/Shanghai",
                                        "ABOARD_HOME": tmp}):
            result = briefing_module.generate_and_store(
                briefing_module.BriefingStore(db_path=Path(tmp) / "test.db"))
            self.assertIn("Today", result["body"])
            self.assertIn("Needs attention", result["body"])
            self.assertIn("invoice", result["body"])
            self.assertEqual(result["unread_count"], 2)
            latest = briefing_module.BriefingStore(
                db_path=Path(tmp) / "test.db").latest()
            self.assertEqual(latest["id"], result["id"])


class SchedulerTests(unittest.TestCase):
    def test_cron_matches(self) -> None:
        monday_8am = datetime(2026, 12, 14, 8, 0, tzinfo=SHANGHAI)
        self.assertTrue(runner.cron_matches("0 8 * * *", monday_8am))
        self.assertFalse(runner.cron_matches("0 9 * * *", monday_8am))
        self.assertTrue(runner.cron_matches("*/15 * * * *",
                                            monday_8am.replace(minute=45)))
        self.assertFalse(runner.cron_matches("*/15 * * * *",
                                             monday_8am.replace(minute=46)))
        sunday = datetime(2026, 12, 13, 18, 0, tzinfo=SHANGHAI)
        self.assertTrue(runner.cron_matches("0 18 * * 0", sunday))

    def test_due_and_catch_up(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state = runner.JobState(db_path=Path(tmp) / "test.db")
            job = Job("daily-briefing", "0 8 * * *", "briefing")
            at_8 = datetime(2026, 12, 15, 8, 0, tzinfo=SHANGHAI)
            self.assertEqual(runner.due_jobs([job], state, at_8), [job])
            state.record(job.name, at_8, "done")
            self.assertEqual(runner.due_jobs([job], state, at_8), [])
            # Next day, daemon starts at 10:30: catch-up fires once.
            next_day = at_8 + timedelta(days=1, hours=2, minutes=30)
            self.assertEqual(runner.due_jobs([job], state, next_day), [job])
            # Before 08:00 with yesterday's run recorded: not due.
            early = at_8 + timedelta(days=1, hours=-1)
            self.assertEqual(runner.due_jobs([job], state, early), [])

    def test_run_due_demo_briefing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict(os.environ, {"ABOARD_DEMO_DATA": "1",
                                        "ABOARD_TIMEZONE": "Asia/Shanghai",
                                        "ABOARD_HOME": tmp}):
            state = runner.JobState(db_path=Path(tmp) / "test.db")
            now = datetime(2026, 12, 15, 8, 0, tzinfo=SHANGHAI)
            results = runner.run_due(now=now, state=state)
            self.assertIn("daily-briefing", results)
            self.assertIn("briefing #", results["daily-briefing"])
            # Second call in the same slot: nothing due.
            self.assertNotIn("daily-briefing",
                             runner.run_due(now=now, state=state))


if __name__ == "__main__":
    unittest.main()
