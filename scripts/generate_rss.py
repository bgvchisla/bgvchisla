#!/usr/bin/env python3
"""Generate feed.xml (RSS 2.0) from existing site content.

Sources (no external requests, no third-party packages):
  * analizi/articles.json  -- own analyses; the description is taken from the
    meta description of analizi/<slug>/index.html when that file exists.
  * news.json              -- aggregated headlines. Only the headline, the
    publisher name and a link to the original article are republished; the
    stored summaries are deliberately not copied into the feed.

The output is deterministic: lastBuildDate is the newest item date, not the
wall clock, so `--check` can verify that feed.xml matches the sources.
Run this script whenever articles.json or news.json changes.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, time
from email.utils import format_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://bgvchisla.com"
FEED_URL = f"{SITE}/feed.xml"
MAX_NEWS_ITEMS = 30
SOFIA = ZoneInfo("Europe/Sofia")
ATOM = "http://www.w3.org/2005/Atom"
ET.register_namespace("atom", ATOM)


def parse_date(value: str) -> datetime:
    """Parse an ISO date or datetime; naive values are read as Sofia time."""
    value = value.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        day = datetime.fromisoformat(value).date()
        return datetime.combine(day, time.min, tzinfo=SOFIA)
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=SOFIA)
    return moment


def meta_description(html: str) -> str | None:
    match = re.search(
        r'<meta\s+name="description"\s+content="([^"]*)"', html, flags=re.IGNORECASE
    )
    return match.group(1).strip() if match else None


def analysis_items() -> list[dict]:
    path = ROOT / "analizi" / "articles.json"
    articles = json.loads(path.read_text(encoding="utf-8"))
    items = []
    for article in articles:
        slug = article["slug"]
        url = f"{SITE}/analizi/{slug}/"
        description = "Анализ на „България в числа“."
        page = ROOT / "analizi" / slug / "index.html"
        if page.exists():
            found = meta_description(page.read_text(encoding="utf-8"))
            if found:
                description = found
        items.append(
            {
                "title": article["title"],
                "link": url,
                "guid": url,
                "guid_is_permalink": True,
                "description": description,
                "category": "Анализи",
                "published": parse_date(article["published_at"]),
            }
        )
    return items


def news_items() -> list[dict]:
    path = ROOT / "news.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    items = []
    for entry in data.get("items", []):
        url = (entry.get("url") or "").strip()
        title = (entry.get("title") or "").strip()
        if not url or not title or not entry.get("published"):
            continue
        publisher = (entry.get("publisher") or entry.get("source") or "").strip()
        description = (
            f"Новина от {publisher}. Връзката води към оригиналната публикация."
            if publisher
            else "Връзката води към оригиналната публикация."
        )
        items.append(
            {
                "title": title,
                "link": url,
                "guid": url,
                "guid_is_permalink": True,
                "description": description,
                "category": "Новини",
                "published": parse_date(entry["published"]),
            }
        )
    items.sort(key=lambda item: item["published"], reverse=True)
    return items[:MAX_NEWS_ITEMS]


def build_feed() -> bytes:
    items = analysis_items() + news_items()
    items.sort(key=lambda item: item["published"], reverse=True)
    if not items:
        raise SystemExit("No items found in analizi/articles.json or news.json")

    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "България в числа — анализи и новини"
    ET.SubElement(channel, "link").text = f"{SITE}/"
    ET.SubElement(channel, "description").text = (
        "Анализи на „България в числа“ по официални данни и подбрани "
        "икономически новини с връзки към първоизточниците. ФАКТИТЕ. БЕЗ ШУМ."
    )
    ET.SubElement(channel, "language").text = "bg"
    ET.SubElement(channel, "lastBuildDate").text = format_datetime(
        items[0]["published"]
    )
    ET.SubElement(
        channel, f"{{{ATOM}}}link",
        {"href": FEED_URL, "rel": "self", "type": "application/rss+xml"},
    )

    for item in items:
        node = ET.SubElement(channel, "item")
        ET.SubElement(node, "title").text = item["title"]
        ET.SubElement(node, "link").text = item["link"]
        ET.SubElement(
            node, "guid",
            {"isPermaLink": "true" if item["guid_is_permalink"] else "false"},
        ).text = item["guid"]
        ET.SubElement(node, "description").text = item["description"]
        ET.SubElement(node, "category").text = item["category"]
        ET.SubElement(node, "pubDate").text = format_datetime(item["published"])

    ET.indent(rss, space="  ")
    body = ET.tostring(rss, encoding="unicode")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n' + body + "\n").encode("utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit non-zero if feed.xml differs from the generated feed",
    )
    args = parser.parse_args()

    generated = build_feed()
    target = ROOT / "feed.xml"
    if args.check:
        current = target.read_bytes() if target.exists() else b""
        if current != generated:
            print("feed.xml is out of date; run scripts/generate_rss.py",
                  file=sys.stderr)
            return 1
        print("feed.xml is up to date")
        return 0
    target.write_bytes(generated)
    print(f"Wrote {target} ({len(generated)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
