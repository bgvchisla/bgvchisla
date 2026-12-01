#!/usr/bin/env python3
"""Regression tests for strict evidence selection and dead-link filtering."""
from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import analysis_evidence


DEAD_URL = (
    "https://www.economic.bg/bg/a/view/"
    "upravljavashtite-poshtadiha-malkite-tyrgovci-ot-novija-danyk-svryhpechalba"
)
# Separate URL for mocked HTTP behavior tests. It must not be in the confirmed-dead denylist.
TEST_URL = "https://example.invalid/editorial-source-test"


class PermanentDeadLinkTests(unittest.TestCase):
    def setUp(self):
        analysis_evidence._URL_STATUS_CACHE.clear()

    def test_404_is_treated_as_permanently_unavailable_using_ranged_get(self):
        seen = {}

        def respond(request, timeout):
            seen["method"] = request.get_method()
            seen["range"] = request.get_header("Range")
            raise HTTPError(request.full_url, 404, "Not Found", None, None)

        with patch.object(analysis_evidence.urllib.request, "urlopen", side_effect=respond):
            self.assertTrue(analysis_evidence._is_permanently_unavailable(TEST_URL))

        self.assertEqual(seen["method"], "GET")
        self.assertEqual(seen["range"], "bytes=0-0")

    def test_independently_confirmed_dead_article_is_blocklisted_without_network_probe(self):
        with patch.object(
            analysis_evidence.urllib.request,
            "urlopen",
            side_effect=AssertionError("Known-dead URL should not be probed again"),
        ):
            self.assertTrue(analysis_evidence._is_permanently_unavailable(DEAD_URL))

    def test_410_is_treated_as_permanently_unavailable(self):
        error = HTTPError(TEST_URL, 410, "Gone", None, None)
        with patch.object(analysis_evidence.urllib.request, "urlopen", side_effect=error):
            self.assertTrue(analysis_evidence._is_permanently_unavailable(TEST_URL))

    def test_403_is_not_assumed_to_be_a_dead_link(self):
        error = HTTPError(TEST_URL, 403, "Forbidden", None, None)
        with patch.object(analysis_evidence.urllib.request, "urlopen", side_effect=error):
            self.assertFalse(analysis_evidence._is_permanently_unavailable(TEST_URL))

    def test_temporary_network_error_fails_open(self):
        with patch.object(
            analysis_evidence.urllib.request,
            "urlopen",
            side_effect=URLError("temporary network error"),
        ):
            self.assertFalse(analysis_evidence._is_permanently_unavailable(TEST_URL))

    def test_dead_link_result_is_cached(self):
        error = HTTPError(TEST_URL, 404, "Not Found", None, None)
        with patch.object(
            analysis_evidence.urllib.request,
            "urlopen",
            side_effect=error,
        ) as urlopen:
            self.assertTrue(analysis_evidence._is_permanently_unavailable(TEST_URL))
            self.assertTrue(analysis_evidence._is_permanently_unavailable(TEST_URL))
            self.assertEqual(urlopen.call_count, 1)


class BulgarianEvidenceSelectionTests(unittest.TestCase):
    def test_confirmed_404_is_skipped_without_weakening_editorial_minimums(self):
        analysis_evidence._URL_STATUS_CACHE.clear()
        now = datetime.now(timezone.utc)
        def item(section, source, title, url, hours_ago):
            return {
                "section": section, "source": source, "title": title, "url": url,
                "published": (now - timedelta(hours=hours_ago)).isoformat(), "summary": "",
            }
        news_fixture = {
            "feed_status": {"ok": 21, "total": 21},
            "items": [
                item("bulgaria", "Economic.bg", "България: бюджетът и икономиката се променят", DEAD_URL, 1),
                item("bulgaria", "БТА", "България отчита промяна в инфлацията", "https://example.com/bta-inflation", 2),
                item("bulgaria", "Investor.bg", "БНБ обсъжда лихвените проценти и кредита", "https://example.com/investor-rates", 3),
                item("europe", "Economic.bg", "КЕВР одобри ново поскъпване на газа", "https://example.com/kevr-gas", 4),
                item("europe", "Investor.bg", "Недофинансирането на БДЖ може да засегне инфраструктурата", "https://example.com/bdz-infrastructure", 5),
                item("europe", "POLITICO", "France threatens to block 'Made in Europe' if Korea and Japan are included", "https://example.com/made-in-europe", 6),
            ],
        }
        original_read_json = analysis_evidence.read_json
        def read_fixture(key):
            return news_fixture if key == "news" else original_read_json(key)
        with patch.object(analysis_evidence, "read_json", side_effect=read_fixture), patch.object(
            analysis_evidence, "_is_permanently_unavailable", side_effect=lambda url: url == DEAD_URL
        ):
            pack = analysis_evidence.get_evidence("bulgaria")
        news_sources = [source for source in pack["sources"]
                        if str(source.get("source_id", "")).startswith("N")]
        self.assertNotIn(DEAD_URL, {source["url"] for source in news_sources})
        self.assertGreaterEqual(len(news_sources), 4)
        domestic = [source for source in news_sources
                    if source.get("editorial_role") == "Български икономически материал"]
        context = [source for source in news_sources
                   if str(source.get("editorial_role", "")).startswith("Международен контекст за България:")]
        publishers = {source["publisher"] for source in news_sources}
        self.assertGreaterEqual(len(domestic), 2)
        self.assertTrue(
            {"https://example.com/kevr-gas", "https://example.com/bdz-infrastructure"}
            & {source["url"] for source in domestic},
            "Bulgarian institutional stories must be recovered from a mislabelled Europe feed",
        )
        self.assertEqual(context[0]["url"], "https://example.com/made-in-europe")
        self.assertGreaterEqual(len(publishers), 2)
        self.assertGreaterEqual(len(pack["sources"]), 9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
