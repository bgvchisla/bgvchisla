#!/usr/bin/env python3
"""Validate inline JavaScript and mobile navigation ARIA markup in index.html."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML_PATH = ROOT / "index.html"


def inline_scripts(source: str) -> list[str]:
    blocks = re.findall(r"<script\b([^>]*)>([\s\S]*?)</script\s*>", source, flags=re.IGNORECASE)
    result = []
    for attrs, body in blocks:
        if re.search(r"\bsrc\s*=", attrs, flags=re.IGNORECASE):
            continue
        if "application/ld+json" in attrs.lower() or "application/json" in attrs.lower():
            continue
        if body.strip():
            result.append(body)
    return result


class FrontendIntegrityTests(unittest.TestCase):
    def test_all_inline_javascript_parses(self):
        source = HTML_PATH.read_text(encoding="utf-8")
        scripts = inline_scripts(source)
        self.assertGreater(len(scripts), 0, "No inline JavaScript blocks were found.")
        with tempfile.TemporaryDirectory() as tmp:
            for index, script in enumerate(scripts):
                path = Path(tmp) / f"inline-{index}.js"
                path.write_text(script, encoding="utf-8")
                result = subprocess.run(
                    ["node", "--check", str(path)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(
                    result.returncode,
                    0,
                    f"Inline script {index} has a JavaScript syntax error:\n{result.stderr}",
                )

    def test_navigation_aria_attributes_are_separate_and_valid(self):
        source = HTML_PATH.read_text(encoding="utf-8")
        self.assertIn("""var ariaCurrent=i===0?' aria-current="page"':'';""", source)
        self.assertIn("""aria-pressed="'+(i?"false":"true")+'"'+ariaCurrent+""", source)
        self.assertNotIn("""aria-pressed="'+(i?"false":"true")+' '+(i===0?""", source)

    def test_only_tab_sections_are_hidden_by_global_section_rule(self):
        source = HTML_PATH.read_text(encoding="utf-8")
        self.assertIn('section[id^="s"]{display:none}', source)
        self.assertIn('section[id^="s"].on{display:block}', source)
        self.assertNotIn('section{display:none}section.on{display:block}', source)
        for label in ("Теми", "Последни анализи", "Последвайте ни"):
            self.assertIn(label, source)

    def test_all_sixteen_controlled_section_ids_exist(self):
        source = HTML_PATH.read_text(encoding="utf-8")
        for index in range(16):
            self.assertIn(f'id="s{index}"', source)

    def test_navigation_titles_are_not_forced_into_clipped_single_lines(self):
        stylesheet = (ROOT / "assets" / "design-system.css").read_text(encoding="utf-8")
        self.assertRegex(
            stylesheet,
            r"#site-content nav#nav \.nav-title\s*\{[^}]*white-space:\s*normal\s*!important",
        )

    def test_news_navigation_button_is_hidden_only_on_desktop(self):
        stylesheet = (ROOT / "assets" / "design-system.css").read_text(encoding="utf-8")
        self.assertIn("@media(min-width:640px)", stylesheet)
        self.assertIn(
            '#site-content nav#nav button[data-i="15"]{display:none!important}',
            stylesheet,
        )


def sitemap_entries() -> list[tuple[str, str]]:
    """Return (loc, lastmod) pairs from sitemap.xml."""
    tree = ET.parse(ROOT / "sitemap.xml")
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    entries = []
    for url in tree.getroot().findall("sm:url", ns):
        loc = url.findtext("sm:loc", default="", namespaces=ns).strip()
        lastmod = url.findtext("sm:lastmod", default="", namespaces=ns).strip()
        entries.append((loc, lastmod))
    return entries


def sitemap_file_for(loc: str) -> Path:
    """Map a canonical sitemap URL to its file in the repository."""
    path = loc.removeprefix("https://bgvchisla.com")
    if path in ("", "/"):
        return ROOT / "index.html"
    if path.endswith("/"):
        return ROOT / path.strip("/") / "index.html"
    return ROOT / (path.strip("/") + ".html")


class SeoIntegrityTests(unittest.TestCase):
    """Guard the canonical URLs Google is asked to index."""

    def test_sitemap_urls_are_canonical_indexable_and_exist(self):
        entries = sitemap_entries()
        self.assertGreaterEqual(len(entries), 20, "Sitemap lost canonical pages.")
        for loc, _lastmod in entries:
            with self.subTest(loc=loc):
                page = sitemap_file_for(loc)
                self.assertTrue(page.is_file(), f"Sitemap URL has no file: {loc} -> {page}")
                source = page.read_text(encoding="utf-8")
                canonical = re.search(r'<link rel="canonical" href="([^"]+)"', source)
                self.assertIsNotNone(canonical, f"No canonical link on {loc}")
                self.assertEqual(canonical.group(1), loc, f"Canonical mismatch on {loc}")
                robots = re.search(r'<meta name="robots" content="([^"]+)"', source)
                if robots:
                    self.assertNotIn("noindex", robots.group(1).lower(), f"noindex on {loc}")

    def test_sitemap_lastmod_is_not_in_the_future(self):
        today = datetime.now(timezone.utc).date()
        for loc, lastmod in sitemap_entries():
            with self.subTest(loc=loc):
                self.assertTrue(lastmod, f"Missing lastmod for {loc}")
                parsed = date.fromisoformat(lastmod)
                self.assertLessEqual(parsed, today, f"Future lastmod for {loc}: {lastmod}")

    def test_key_pages_have_one_h1_title_and_description(self):
        for loc, _lastmod in sitemap_entries():
            with self.subTest(loc=loc):
                source = sitemap_file_for(loc).read_text(encoding="utf-8")
                self.assertEqual(
                    len(re.findall(r"<h1\b", source, flags=re.IGNORECASE)), 1,
                    f"Expected exactly one H1 on {loc}",
                )
                title = re.search(r"<title>([^<]+)</title>", source, flags=re.IGNORECASE)
                self.assertIsNotNone(title, f"No title on {loc}")
                self.assertTrue(title.group(1).strip(), f"Empty title on {loc}")
                description = re.search(
                    r'<meta name="description" content="([^"]+)"', source, flags=re.IGNORECASE
                )
                self.assertIsNotNone(description, f"No meta description on {loc}")
                self.assertTrue(description.group(1).strip(), f"Empty meta description on {loc}")

    def test_llms_txt_covers_every_sitemap_page(self):
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("Как да цитирате", llms)
        for loc, _lastmod in sitemap_entries():
            with self.subTest(loc=loc):
                self.assertIn(loc, llms, f"llms.txt is missing {loc}")

    def test_topic_pages_have_a_short_answer(self):
        topics = (
            "tseni-i-inflatsia", "dalg-i-byudzhet", "banki",
            "dohodi-bednost-pensii", "pazar-na-truda", "ikonomika-i-bvp",
            "balgaria-v-es", "demografia", "regioni", "biznes-klimat",
        )
        for topic in topics:
            with self.subTest(topic=topic):
                source = (ROOT / topic / "index.html").read_text(encoding="utf-8")
                self.assertIn('id="short-answer"', source)
                self.assertIn("Кратък отговор:", source)

    def test_homepage_kpi_grid_has_static_fallback_numbers(self):
        source = HTML_PATH.read_text(encoding="utf-8")
        grid = re.search(r'<div class="g" id="k0">(.*?)</div>\s*<div class="tip">', source, flags=re.S)
        self.assertIsNotNone(grid, "Homepage KPI grid k0 not found")
        self.assertIn("Годишна инфлация", grid.group(1))
        self.assertIn("Дефицит по КФП", grid.group(1))

    def test_english_page_is_not_stale(self):
        source = (ROOT / "en" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("Annual consumer price inflation in October 2026", source)
        self.assertNotIn("balance to October 2026", source)
        self.assertIn("Bulgarian version is updated first", source)

    def test_internal_links_to_topics_and_analyses_exist(self):
        known = {loc.removeprefix("https://bgvchisla.com") or "/" for loc, _ in sitemap_entries()}
        known.add("/feed.xml")
        for loc, _lastmod in sitemap_entries():
            source = sitemap_file_for(loc).read_text(encoding="utf-8")
            for href in re.findall(r'href="(/[^"#?]*)"', source):
                if href.startswith("/assets/"):
                    continue
                with self.subTest(page=loc, href=href):
                    self.assertIn(href, known, f"{loc} links to unknown internal URL {href}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
