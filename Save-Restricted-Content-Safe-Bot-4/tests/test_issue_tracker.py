import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from issue_tracker import DailyIssueTracker


class DailyIssueTrackerTests(unittest.TestCase):
    def test_aggregates_waits_and_marks_daily_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            tracker = DailyIssueTracker(Path(directory) / "issues.sqlite3")

            day, first_count = tracker.record("bot authorization", "FloodWait", 120)
            _, second_count = tracker.record("bot authorization", "FloodWait", 60)
            tracker.mark_status(day, "bot authorization", "FloodWait", "recovered")
            tracker.mark_status(day, "bot authorization", "FloodWait", "elapsed")
            reopened_tracker = DailyIssueTracker(Path(directory) / "issues.sqlite3")
            rows = reopened_tracker.pending_summary_rows(
                (date.fromisoformat(day) + timedelta(days=1)).isoformat()
            )

            self.assertEqual((first_count, second_count), (1, 2))
            self.assertEqual(rows[0][3:8], (2, 180, 120, 1, 1))

            reopened_tracker.mark_summarized(rows)
            self.assertEqual(reopened_tracker.pending_summary_rows("9999-12-31"), [])


if __name__ == "__main__":
    unittest.main()
