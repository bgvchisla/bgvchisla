#!/usr/bin/env python3
"""Offline tests for the external news workflow dispatcher."""
import json
import unittest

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

    def test_requires_token(self):
        with self.assertRaisesRegex(ValueError, "GITHUB_TOKEN is required"):
            build_request("", "bgvchisla/bgvchisla")

    def test_requires_repository_owner_and_name(self):
        with self.assertRaisesRegex(ValueError, "GITHUB_REPOSITORY"):
            build_request("test-token", "invalid")


if __name__ == "__main__":
    unittest.main()
