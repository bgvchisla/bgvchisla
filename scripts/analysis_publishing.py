#!/usr/bin/env python3
"""Publish generated analyses in the website's current directory/registry format."""
from __future__ import annotations

import html
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

BASE_URL = "https://bgvchisla.com"


def modernize_page(page: str, slug: str, title: str, summary: str) -> str:
    canonical_url = f"{BASE_URL}/analizi/{slug}/"
    canonical = f'<link rel="canonical" href="{canonical_url}">'
    page, count = re.subn(r'<link rel="canonical" href="[^"]*">', lambda _: canonical, page, count=1)
    if count != 1:
        raise RuntimeError("Не е намерен еднозначен canonical елемент.")

    byline = re.search(
        r'<div class="meta">Редакция БЪЛГАРИЯ В ЧИСЛА\s*/\s*([^<]+)</div>',
        page,
        flags=re.I,
    )
    if not byline:
        raise RuntimeError("Липсва авторската позиция за модернизиране на статията.")
    byline_html = (
        '<div class="byline">Редакция БЪЛГАРИЯ В ЧИСЛА / '
        + html.escape(byline.group(1).strip())
        + "</div>"
    )
    page = page[:byline.start()] + byline_html + page[byline.end():]

    if 'property="og:title"' not in page or 'property="og:description"' not in page:
        head_end = page.find("</head>")
        if head_end < 0:
            raise RuntimeError("Липсва затварящ head елемент.")
        social = (
            f'<meta property="og:title" content="{html.escape(title, quote=True)}">\n'
            f'<meta property="og:description" content="{html.escape(summary, quote=True)}">\n'
        )
        page = page[:head_end] + social + page[head_end:]

    # The independent Gemini URL Context verifier extracts only the visible,
    # reader-facing primary-source list. Mark the actual list explicitly.
    source_list = re.search(
        r'(<div class="sources"[^>]*>[\s\S]*?<ol)([^>]*)>',
        page,
        flags=re.I,
    )
    if not source_list:
        raise RuntimeError("Липсва видимият списък с първоизточници.")
    attrs = source_list.group(2)
    class_match = re.search(r"""class=["']([^"']*)["']""", attrs, flags=re.I)
    if class_match:
        classes = class_match.group(1).split()
        if "source-list" not in classes:
            classes.append("source-list")
        attrs = attrs[:class_match.start()] + 'class="' + " ".join(classes) + '"' + attrs[class_match.end():]
    else:
        attrs += ' class="source-list"'
    page = page[:source_list.start()] + source_list.group(1) + attrs + ">" + page[source_list.end():]

    css = """
:root{--navy:#24384f;--blue:#315f91;--risk:#b64b45}
.byline{color:#718096;font-size:.8rem;margin:12px 0 20px}
@media(max-width:640px){main{padding-left:14px;padding-right:14px}h1{font-size:2rem}}
"""
    if "</style>" not in page:
        raise RuntimeError("Липсва style блок.")
    page = page.replace("</style>", css + "\n</style>", 1)

    required = (
        '<html lang="bg">',
        canonical,
        'property="og:title"',
        'property="og:description"',
        '<div class="byline">',
        "--navy:#24384f",
        "--blue:#315f91",
        "--risk:#b64b45",
        "@media(max-width:640px)",
        "<article>",
        "</article>",
        '<ol class="source-list">',
    )
    missing = [token for token in required if token not in page]
    if missing:
        raise RuntimeError("Статията не покрива договора за публикация: " + ", ".join(missing))
    return page


def update_archive(path: Path, slug: str, row: dict[str, Any], date_label: str) -> None:
    archive = path.read_text(encoding="utf-8")
    href = f'/analizi/{slug}/'
    if href in archive:
        raise RuntimeError("Статията вече присъства в архива.")
    match = re.search(r'(<div class="grid">)([\s\S]*?)(</div>)', archive, flags=re.I)
    if not match or len(re.findall(r'<div class="grid">', archive, flags=re.I)) != 1:
        raise RuntimeError("Не е намерена еднозначна grid секция в архива.")

    lane_label = "БЪЛГАРИЯ · ИКОНОМИКА" if row["lane"] == "bulgaria" else "СВЯТ · ИКОНОМИКА"
    card = (
        f'<a class="article-card" href="{href}">'
        f'<span class="article-meta">{lane_label} · {html.escape(date_label)}</span>'
        f'<strong>{html.escape(row["title"])}</strong>'
        f'<span class="article-excerpt">{html.escape(row["summary"])}</span>'
        '<span class="article-read">КЪМ АНАЛИЗА ↗</span>'
        "</a>"
    )
    updated = archive[:match.start()] + match.group(1) + "\n" + card + match.group(2) + match.group(3) + archive[match.end():]
    path.write_text(updated, encoding="utf-8")


def _homepage_cards(registry: list[dict[str, Any]]) -> str:
    rows = sorted(
        registry,
        key=lambda item: str(item.get("published_at") or item.get("date") or ""),
        reverse=True,
    )[:3]
    cards = []
    for index, row in enumerate(rows):
        slug = normalize_slug(str(row["slug"]))
        href = f"/analizi/{slug}/"
        raw_date = str(row.get("published_at") or row.get("date") or "")
        parts = raw_date[:10].split("-")
        date_label = ".".join(reversed(parts)) if len(parts) == 3 else raw_date
        lane_label = "БЪЛГАРИЯ" if row.get("lane") == "bulgaria" else "СВЯТ"
        category = str(row.get("category") or "ИКОНОМИКА")
        excerpt = str(row.get("excerpt") or row.get("summary") or "")
        style = ' style="margin-top:18px"' if index else ""
        cards.append(
            f" <article{style}>\n"
            f'  <p style="margin:0 0 6px;color:#9b7445;font-size:.72rem;font-weight:800;letter-spacing:.08em">'
            f"{html.escape(lane_label)} · {html.escape(category)} · {html.escape(date_label)}</p>\n"
            f'  <h3 style="margin:0 0 8px;color:#24384f"><a href="{href}">{html.escape(str(row["title"]))}</a></h3>\n'
            + (f'  <p style="margin:0 0 12px;color:#52657a">{html.escape(excerpt)}</p>\n' if excerpt else "")
            + f'  <p style="margin:0"><a href="{href}">Към анализа</a> · <a href="/analizi/">Всички анализи</a></p>\n'
            " </article>"
        )
    return "\n".join(cards)


def update_homepage(path: Path, registry: list[dict[str, Any]]) -> None:
    """Sync only the homepage latest-analyses cards from articles.json. Idempotent."""
    page = path.read_text(encoding="utf-8")
    pattern = re.compile(
        r"(<!-- latest-analyses:start -->\n)[\s\S]*?(\n<!-- latest-analyses:end -->)"
    )
    updated, count = pattern.subn(
        lambda match: match.group(1) + _homepage_cards(registry) + match.group(2),
        page,
        count=1,
    )
    if count != 1:
        raise RuntimeError("Не е намерен еднозначен latest-analyses блок в index.html.")
    if updated != page:
        path.write_text(updated, encoding="utf-8")


def validate_homepage(path: Path, registry: list[dict[str, Any]]) -> None:
    """Fail when homepage cards do not match the registry's latest three."""
    page = path.read_text(encoding="utf-8")
    match = re.search(
        r"<!-- latest-analyses:start -->([\s\S]*?)<!-- latest-analyses:end -->", page
    )
    if not match:
        raise RuntimeError("Липсва latest-analyses блок в index.html.")
    found = re.findall(r'href="/analizi/([^"/]+)/"', match.group(1))
    # Each card links twice (title + read link); keep first occurrence order.
    ordered = list(dict.fromkeys(found))
    expected = [
        normalize_slug(str(row["slug"]))
        for row in sorted(
            registry,
            key=lambda item: str(item.get("published_at") or item.get("date") or ""),
            reverse=True,
        )[:3]
    ]
    if ordered != expected:
        raise RuntimeError(
            f"Началната страница не съвпада с регистъра: {ordered} != {expected}"
        )


def update_sitemap(path: Path, canonical_url: str) -> None:
    sitemap = path.read_text(encoding="utf-8")
    if canonical_url in sitemap:
        raise RuntimeError("Canonical URL вече присъства в sitemap.xml.")
    if "</urlset>" not in sitemap:
        raise RuntimeError("Липсва затварящ urlset елемент.")
    sitemap = sitemap.replace(
        "</urlset>",
        f"  <url><loc>{html.escape(canonical_url)}</loc></url>\n</urlset>",
        1,
    )
    path.write_text(sitemap, encoding="utf-8")


def normalize_slug(value: str) -> str:
    """Normalize legacy generator slugs after truncation, preserving safe URL characters."""
    slug = re.sub(r"[^a-z0-9]+", "-", str(value).lower()).strip("-")
    slug = slug[:60].strip("-")
    if not slug:
        raise RuntimeError("Заглавието не може да бъде преобразувано във валиден slug.")
    return slug


def publish_article(
    root: Path,
    article: dict[str, Any],
    lane: str,
    now: datetime,
    date_label: str,
    rendered_page: str,
    slug: str,
) -> Path:
    if lane not in {"bulgaria", "world"}:
        raise ValueError("Непознато редакционно направление.")
    slug = normalize_slug(slug)
    analysis_dir = root / "analizi"
    page_path = analysis_dir / slug / "index.html"
    registry_path = analysis_dir / "articles.json"
    archive_path = analysis_dir / "index.html"
    sitemap_path = root / "sitemap.xml"
    if page_path.exists():
        raise RuntimeError("Отказвам презапис на съществуваща статия.")

    source_index = article.get("_src", {})
    source_urls = []
    for source_id in article.get("used_source_ids", []):
        source = source_index.get(source_id)
        url = str((source or {}).get("url", ""))
        if not url.startswith("https://"):
            raise RuntimeError(f"Невалиден използван първоизточник: {source_id}")
        source_urls.append(url)
    source_urls = sorted(set(source_urls))
    if len(source_urls) < 4:
        raise RuntimeError("Статията трябва да цитира поне четири различни първоизточника.")

    page = modernize_page(rendered_page, slug, str(article["title"]), str(article["summary"]))
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    if not isinstance(registry, list):
        raise RuntimeError("Регистърът на анализите не е JSON списък.")
    if any(str(item.get("slug", "")) == slug for item in registry):
        raise RuntimeError("Slug вече присъства в регистъра.")

    row = {
        "slug": slug,
        "title": str(article["title"]),
        "summary": str(article["summary"]),
        "published_at": now.date().isoformat(),
        "lane": lane,
        "source_urls": source_urls,
    }
    page_path.parent.mkdir(parents=True, exist_ok=True)
    page_path.write_text(page, encoding="utf-8")
    registry.insert(0, row)
    registry.sort(
        key=lambda item: str(item.get("published_at") or item.get("date") or ""),
        reverse=True,
    )
    registry_path.write_text(json.dumps(registry[:100], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    update_archive(archive_path, slug, row, date_label)
    homepage_path = root / "index.html"
    if homepage_path.exists():
        update_homepage(homepage_path, registry)
    update_sitemap(sitemap_path, f"{BASE_URL}/analizi/{slug}/")
    # llms.txt is the plain-text map for AI agents; keep it in step with the
    # sitemap and the analysis registry instead of letting it go stale.
    from generate_llms_txt import render_llms_txt

    (root / "llms.txt").write_text(render_llms_txt(root), encoding="utf-8")
    print(
        f"Създадена е статията /analizi/{slug}/; "
        f"думи={article.get('_words', 0)}; източници={len(source_urls)}."
    )
    return page_path
