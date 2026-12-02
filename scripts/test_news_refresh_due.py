#!/usr/bin/env python3
"""Unit tests for the shared news workflow cadence gate."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_news_refresh_due


class NewsRefreshCadenceTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)

    def test_skips_after_a_recent_successful_run_from_any_event(self):
        runs = [
            {"databaseId": 20, "updatedAt": "2026-12-02T11:55:00Z", "conclusion": "success", "event": "workflow_dispatch"},
        ]
        should_run, _ = check_news_refresh_due.should_refresh(runs, "21", self.now)
        self.assertFalse(should_run)

    def test_runs_when_previous_success_is_older_than_cooldown(self):
        runs = [
            {"databaseId": 20, "updatedAt": "2026-12-02T11:40:00Z", "conclusion": "success", "event": "schedule"},
        ]
        should_run, _ = check_news_refresh_due.should_refresh(runs, "21", self.now)
        self.assertTrue(should_run)

    def test_skips_when_an_earlier_run_is_still_active(self):
        runs = [
            {"databaseId": 20, "status": "in_progress", "conclusion": None},
        ]
        should_run, reason = check_news_refresh_due.should_refresh(runs, "21", self.now)
        self.assertFalse(should_run)
        self.assertIn("avoiding duplicate", reason)

    def test_retries_after_a_failed_run_even_if_it_is_recent(self):
        runs = [
            {"databaseId": 20, "updatedAt": "2026-12-02T11:59:00Z", "conclusion": "failure", "event": "workflow_dispatch"},
        ]
        should_run, _ = check_news_refresh_due.should_refresh(runs, "21", self.now)
        self.assertTrue(should_run)

    def test_fails_open_when_previous_timestamp_is_invalid(self):
        runs = [{"databaseId": 20, "updatedAt": "not-a-date", "conclusion": "success"}]
        should_run, _ = check_news_refresh_due.should_refresh(runs, "21", self.now)
        self.assertTrue(should_run)

    def test_runs_when_no_previous_run_exists(self):
        should_run, _ = check_news_refresh_due.should_refresh([], "21", self.now)
        self.assertTrue(should_run)

    def test_worker_deploy_workflow_uses_scoped_credentials(self):
        workflow = (ROOT / ".github/workflows/deploy-news-scheduler.yml").read_text(encoding="utf-8")
        self.assertIn("cloudflare/wrangler-action@v4", workflow)
        self.assertIn("CLOUDFLARE_WORKERS_API_TOKEN", workflow)
        self.assertIn("NEWS_SCHEDULER_GITHUB_TOKEN", workflow)
        self.assertIn("GITHUB_TOKEN", workflow)
        self.assertIn("branches: [main]", workflow)


if __name__ == "__main__":
    unittest.main(verbosity=2)
