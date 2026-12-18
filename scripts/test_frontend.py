#!/usr/bin/env python3
"""Validate inline JavaScript and mobile navigation ARIA markup in index.html."""
from __future__ import annotations

import json
import re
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

    def test_latest_analyses_sync_from_articles_json(self):
        source = HTML_PATH.read_text(encoding="utf-8")
        articles = json.loads((ROOT / "analizi" / "articles.json").read_text(encoding="utf-8"))
        latest = sorted(articles, key=lambda a: a["published_at"], reverse=True)[:2]
        self.assertIn('id="latest-analyses"', source)
        self.assertIn('fetch("analizi/articles.json"', source)
        for article in latest:
            self.assertIn(f'/analizi/{article["slug"]}/', source)
            self.assertIn("category", article)
            self.assertIn("excerpt", article)

    def test_page_updated_date_is_dynamic_not_stale(self):
        source = HTML_PATH.read_text(encoding="utf-8")
        self.assertIn('id="page-updated"', source)
        self.assertIn('fetch("news.json"', source)
        self.assertNotIn("Последна актуализация на страницата: 13.12.2026", source)

    def test_news_navigation_button_is_hidden_only_on_desktop(self):
        stylesheet = (ROOT / "assets" / "design-system.css").read_text(encoding="utf-8")
        self.assertIn("@media(min-width:640px)", stylesheet)
        self.assertIn(
            '#site-content nav#nav button[data-i="15"]{display:none!important}',
            stylesheet,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
