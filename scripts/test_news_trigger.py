#!/usr/bin/env python3
"""Offline tests for the external news workflow dispatcher."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

from trigger_news_workflow import build_request


class NewsTriggerTests(unittest.TestCase):
    def test_builds_workflow_dispatch_with_render_source(self):
        request = build_request("test-token", "bgvchisla/bgvchisla")
        self.assertEqual(request.full_url, "https://api.github.com/repos/bgvchisla/bgvchisla/actions/workflows/update-news.yml/dispatches")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-token")
        self.assertEqual(request.get_header("X-github-api-version"), "2022-11-28")
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload, {
            "ref": "main",
            "inputs": {"trigger_source": "render-cron"},
        })

    def test_workflow_limits_freshness_guard_to_schedule_and_external_dispatch(self):
        workflow = (ROOT / ".github/workflows/update-news.yml").read_text(encoding="utf-8")
        self.assertIn('trigger_source:', workflow)
        self.assertIn('default: "manual"', workflow)
        self.assertIn('event_name == "schedule"', workflow)
        self.assertIn('trigger_source == "render-cron"', workflow)
        self.assertIn("age_seconds < 600", workflow)

    def test_render_blueprint_runs_external_trigger_every_ten_minutes(self):
        blueprint = (ROOT / "render.yaml").read_text(encoding="utf-8")
        self.assertIn('schedule: "*/10 * * * *"', blueprint)
        self.assertIn("python scripts/trigger_news_workflow.py", blueprint)
        self.assertIn("sync: false", blueprint)

    def test_requires_token(self):
        with self.assertRaisesRegex(ValueError, "GITHUB_TOKEN is required"):
            build_request("", "bgvchisla/bgvchisla")

    def test_requires_repository_owner_and_name(self):
        with self.assertRaisesRegex(ValueError, "GITHUB_REPOSITORY"):
            build_request("test-token", "invalid")


if __name__ == "__main__":
    unittest.main()
