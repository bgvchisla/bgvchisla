#!/usr/bin/env python3
"""Regression tests for significance-first editorial news selection."""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import update_news


NOW = datetime(2026, 11, 23, 12, 0, tzinfo=timezone.utc)


class EditorialScoringTests(unittest.TestCase):
    def test_strategic_national_investment_outranks_minor_regional_notice(self):
        investment = {
            "section": "bulgaria",
            "feed_id": "investor-economy",
            "source": "Investor.bg – Икономика и политика",
            "title": "Саудитска Арабия обмисля инвестиции в индустриални паркове и производство на електромобили в България",
            "summary": "Потенциални инвестиции в индустриални паркове и производство с висока добавена стойност.",
            "published": "2026-11-23T08:14:00+00:00",
        }
        regional_jobs = {
            "section": "bulgaria",
            "feed_id": "bta-bulgaria",
            "source": "БТА",
            "title": "Общо 13 свободни работни места за специалисти с висше образование обяви Бюрото по труда в Монтана",
            "summary": "Всичките свободни работни места са за лекари и медицински лаборант в болницата в Монтана.",
            "published": "2026-11-23T08:42:00+00:00",
        }
        investment_components = update_news.editorial_priority_components(investment, NOW)
        regional_components = update_news.editorial_priority_components(regional_jobs, NOW)
        self.assertGreater(investment_components["strategic_significance"], regional_components["strategic_significance"])
        self.assertGreater(investment_components["national_impact"], regional_components["national_impact"])
        self.assertGreater(investment_components["score"], regional_components["score"])

    def test_score_contains_all_six_editorial_dimensions(self):
        item = {
            "feed_id": "economic-bg",
            "title": "Инфлацията и лихвените проценти влияят върху бизнеса и домакинствата",
            "summary": "Промените в цените и кредита имат национално отражение.",
            "published": "2026-11-23T10:00:00+00:00",
        }
        components = update_news.editorial_priority_components(item, NOW)
        self.assertEqual(
            set(components) - {"score", "weights"},
            {
                "economic_significance",
                "national_impact",
                "household_business_impact",
                "strategic_significance",
                "timeliness",
                "source_reliability",
            },
        )
        self.assertEqual(sum(components["weights"].values()), 1.0)
        self.assertGreaterEqual(components["score"], 0)
        self.assertLessEqual(components["score"], 100)

    def test_newer_article_wins_even_when_its_significance_score_is_lower(self):
        items = [
            {"title": "Older high relevance", "published": "2026-11-22T14:00:00+00:00", "priority_score": 80, "section": "bulgaria"},
            {"title": "Newer same relevance", "published": "2026-11-23T07:50:00+00:00", "priority_score": 80, "section": "bulgaria"},
            {"title": "Newest but less important", "published": "2026-11-23T09:50:00+00:00", "priority_score": 35, "section": "bulgaria"},
        ]
        result = update_news.select_news_items(items, limit=3)
        self.assertEqual(
            [item["title"] for item in result],
            ["Newest but less important", "Newer same relevance", "Older high relevance"],
        )

    def test_fresh_lead_overtakes_stale_weekly_roundup_without_removing_it(self):
        now = datetime(2026, 11, 23, 14, 15, tzinfo=timezone.utc)
        stale_weekly_roundup = {
            "section": "bulgaria",
            "publisher": "Economic.bg",
            "source": "Economic.bg",
            "title": "Седмични новини: България ще строи целия жп тунел „Деве баир“",
            "published": "2026-11-22T15:30:13+00:00",
            "priority_score": 67,
        }
        fresh_business_story = {
            "section": "bulgaria",
            "publisher": "Economic.bg",
            "source": "Economic.bg",
            "title": "Бизнесът има достъп до 81.5 млн. евро за иновации и развитие на технологии",
            "published": "2026-11-23T13:04:47+00:00",
            "priority_score": 54,
        }

        self.assertFalse(update_news.is_lead_eligible(stale_weekly_roundup, now))
        self.assertTrue(update_news.is_lead_eligible(fresh_business_story, now))
        selected = update_news.select_news_items(
            [stale_weekly_roundup, fresh_business_story],
            limit=2,
            now=now,
        )
        self.assertEqual(selected[0]["title"], fresh_business_story["title"])
        self.assertIn(stale_weekly_roundup, selected)

    def test_oldest_available_story_is_not_marked_as_fresh_lead(self):
        now = datetime(2026, 11, 23, 14, 15, tzinfo=timezone.utc)
        stale = {
            "section": "bulgaria",
            "publisher": "Economic.bg",
            "published": "2026-11-22T15:30:13+00:00",
            "priority_score": 67,
            "title": "Седмичен обзор",
        }
        self.assertFalse(update_news.is_lead_eligible(stale, now))

    def test_oldest_available_story_is_not_marked_as_fresh_lead(self):
        now = datetime(2026, 11, 23, 14, 15, tzinfo=timezone.utc)
        stale = {
            "section": "bulgaria",
            "publisher": "Economic.bg",
            "published": "2026-11-22T15:30:13+00:00",
            "priority_score": 67,
            "title": "Седмичен обзор",
        }
        self.assertFalse(update_news.is_lead_eligible(stale, now))

    def test_wall_street_and_asian_market_stories_are_classified_as_world(self):
        item = {
            "feed_id": "investor-finance",
            "section": "bulgaria",
            "title": "Сривът на Уолстрийт потопи и технологичните компании в Азия",
            "summary": "Азиатските пазари реагираха на понижението.",
        }
        self.assertEqual(update_news.classify_investor_section(item)["section"], "europe")


class ChronologicalSelectionTests(unittest.TestCase):
    def test_newest_publications_remain_first_across_publishers(self):
        items = [
            {"title": "Older BNB", "published": "2026-11-25T10:00:00+00:00", "priority_score": 99,
             "publisher": "БНБ", "section": "bulgaria"},
            {"title": "Newest BTA", "published": "2026-12-01T14:04:00+00:00", "priority_score": 10,
             "publisher": "БТА", "section": "bulgaria"},
            {"title": "Middle Investor", "published": "2026-12-01T13:00:00+00:00", "priority_score": 90,
             "publisher": "Investor.bg", "section": "bulgaria"},
        ]
        selected = update_news.select_news_items(items, limit=3)
        self.assertEqual([item["title"] for item in selected],
                         ["Newest BTA", "Middle Investor", "Older BNB"])

    def test_publisher_diversity_never_overrides_publication_time(self):
        items = [
            {"title": f"Investor {i}", "published": f"2026-12-01T{12-i:02d}:00:00+00:00",
             "priority_score": 100-i, "feed_id": "investor-bg", "source": "Investor.bg",
             "section": "bulgaria"}
            for i in range(4)
        ] + [
            {"title": "BTA latest", "published": "2026-12-01T11:30:00+00:00",
             "priority_score": 1, "feed_id": "bta-bulgaria", "source": "БТА",
             "section": "bulgaria"}
        ]
        selected = update_news.select_news_items(items, limit=5, top_window=2, max_per_publisher=1)
        dates = [update_news.publication_datetime(item) for item in selected]
        self.assertEqual(dates, sorted(dates, reverse=True))
        self.assertEqual(selected[1]["title"], "BTA latest")


class RelatedCoverageTests(unittest.TestCase):
    def test_related_union_protests_are_grouped_but_both_sources_are_kept(self):
        blagoevgrad = {
            "section": "bulgaria",
            "feed_id": "bta-bulgaria",
            "source": "БТА",
            "title": "Социални работници в Благоевград стачкуваха предупредително с искания, свързани с правата на работещите в сферата",
            "summary": "Служители на Регионална дирекция за социално подпомагане участват в стачка, организирана от синдиката на административните служители „Подкрепа“.",
            "url": "https://example.com/news/blagoevgrad",
            "published": "2026-11-23T08:34:00+00:00",
            "priority_score": 68,
            "publisher": "БТА",
        }
        ruse = {
            "section": "bulgaria",
            "feed_id": "bta-bulgaria",
            "source": "БТА",
            "title": "Служители от Регионална дирекция Социално подпомагане излязоха на протест в Русе с искане за по-високи заплати",
            "summary": "Стачката е организирана от Конфедерацията на труда „Подкрепа“.",
            "url": "https://example.com/news/ruse",
            "published": "2026-11-23T08:14:00+00:00",
            "priority_score": 65,
            "publisher": "БТА",
        }
        grouped = update_news.deduplicate_related_events([blagoevgrad, ruse])
        self.assertEqual(len(grouped), 1)
        self.assertEqual(grouped[0]["url"], blagoevgrad["url"])
        self.assertEqual(grouped[0]["related_count"], 1)
        self.assertEqual(grouped[0]["related_items"][0]["url"], ruse["url"])

    def test_nationwide_rzok_salary_protests_are_grouped_across_regions(self):
        haskovo = {
            "title": "Служители на РЗОК в Хасково се присъединиха към националния протест с искане за по-високи заплати",
            "summary": "Работещите в районната здравноосигурителна каса настояват за увеличение на възнагражденията.",
            "url": "https://example.com/news/rzok-haskovo",
            "published": "2026-12-02T09:44:39+00:00",
            "priority_score": 53,
            "source": "БТА",
        }
        gabrovo = {
            "title": "Служители на РЗОК – Габрово настояват за 350 евро допълнително към заплатите",
            "summary": "Работещите в районната здравноосигурителна каса се включиха в националния протест.",
            "url": "https://example.com/news/rzok-gabrovo",
            "published": "2026-12-02T09:44:56+00:00",
            "priority_score": 49,
            "source": "БТА",
        }
        grouped = update_news.deduplicate_related_events([haskovo, gabrovo])
        self.assertEqual(len(grouped), 1)
        self.assertEqual(grouped[0]["related_count"], 1)
        self.assertEqual(grouped[0]["related_items"][0]["url"], haskovo["url"])

    def test_unrelated_local_protests_are_not_automatically_grouped(self):
        water_protest = {
            "title": "Жители на квартал в Пловдив протестираха заради прекъснато водоснабдяване",
            "summary": "Организаторите настояват за спешно отстраняване на аварията.",
            "published": "2026-11-23T08:20:00+00:00",
        }
        wage_protest = {
            "title": "Служители на регионална дирекция протестираха за по-високи заплати",
            "summary": "Синдикатът „Подкрепа“ организира акцията.",
            "published": "2026-11-23T08:10:00+00:00",
        }
        grouped = update_news.deduplicate_related_events([water_protest, wage_protest])
        self.assertEqual(len(grouped), 2)


class HomepageOrderingTests(unittest.TestCase):
    def test_homepage_uses_an_18_hour_freshness_window_for_lead_news(self):
        homepage = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("var NEWS_LEAD_MAX_AGE_HOURS=18;", homepage)
        self.assertIn("function isFreshLeadNews(item,now){", homepage)
        self.assertIn('article.className = leadItem && item===leadItem ? "news-item news-lead" : "news-item";', homepage)

    def test_homepage_orders_strictly_by_publication_time(self):
        homepage = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("function sortNewsChronologically(items){", homepage)
        self.assertIn("items=sortNewsChronologically(items);", homepage)
        self.assertNotIn("sortNewsByEditorialPriority", homepage)
        self.assertIn("if(tb!==ta)return tb-ta;", homepage)

    def test_homepage_features_highest_scored_fresh_story_without_reordering(self):
        homepage = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("function selectEditorialLead(items,now){", homepage)
        self.assertIn("var leadItem=selectEditorialLead(items.slice(0,editorialTopCount),Date.now());", homepage)
        self.assertIn("score>bestScore", homepage)
        self.assertIn("if(tb!==ta)return tb-ta;", homepage)
        self.assertIn("items=sortNewsChronologically(items);", homepage)

    def test_news_workflow_requires_at_least_80_percent_healthy_feeds(self):
        workflow = (ROOT / ".github/workflows/update-news.yml").read_text(encoding="utf-8")
        self.assertIn("required_ok = max(8, (total * 4 + 4) // 5)", workflow)
        self.assertIn("Feed health below the 80% publication threshold", workflow)

    def test_homepage_does_not_defer_newer_stories_for_publisher_diversity(self):
        homepage = (ROOT / "index.html").read_text(encoding="utf-8")
        sorter = homepage.split("function sortNewsChronologically(items){", 1)[1].split(
            "function renderNews(target,items){", 1
        )[0]
        self.assertNotIn("publisherCounts", sorter)
        self.assertNotIn("deferred", sorter)
        self.assertIn("sorted.editorialTopCount=Math.min(10,sorted.length);", sorter)

    def test_homepage_renders_related_coverage_links(self):
        homepage = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("item.related_items.length", homepage)
        self.assertIn("Още отразявания: ", homepage)
        self.assertIn('relatedLink.rel="noopener noreferrer"', homepage)


class AutomationRegressionTests(unittest.TestCase):
    def test_news_workflow_uses_staggered_schedule_and_serialized_queue(self):
        workflow = (ROOT / ".github/workflows/update-news.yml").read_text(encoding="utf-8")
        self.assertIn("7,22,37,52 * * * *", workflow)
        self.assertIn("group: news-pipeline", workflow)
        self.assertIn("cancel-in-progress: false", workflow)
        self.assertIn("queue: max", workflow)

    def test_news_collector_and_auto_merge_share_a_dedicated_queue(self):
        workflow = (ROOT / ".github/workflows/update-news.yml").read_text(encoding="utf-8")
        merger = (ROOT / ".github/workflows/auto-merge-news.yml").read_text(encoding="utf-8")
        self.assertIn("group: news-pipeline", workflow)
        self.assertIn("group: news-pipeline", merger)
        self.assertIn("cancel-in-progress: false", merger)
        self.assertIn("queue: max", merger)

    def test_news_workflow_rejects_missing_dates_and_chronology_inversions(self):
        workflow = (ROOT / ".github/workflows/update-news.yml").read_text(encoding="utf-8")
        self.assertIn("Missing news update/check timestamps.", workflow)
        self.assertIn("News chronology is not descending.", workflow)
        self.assertIn("datetime.fromisoformat", workflow)
        self.assertIn("Publication timestamp has no timezone:", workflow)

    def test_shared_production_workflows_keep_a_serialized_queue(self):
        workflow_dir = ROOT / ".github/workflows"
        shared = []
        for path in workflow_dir.glob("*.yml"):
            content = path.read_text(encoding="utf-8")
            if "group: production-data-refresh" in content:
                shared.append(content)
        self.assertGreaterEqual(len(shared), 8)
        for content in shared:
            self.assertIn("cancel-in-progress: false", content)
            self.assertIn("queue: max", content)

    def test_news_pr_script_avoids_backtick_command_substitution(self):
        script = (ROOT / "scripts/create_or_update_news_pr.sh").read_text(encoding="utf-8")
        self.assertNotIn(chr(96) + "news.json" + chr(96), script)
        self.assertNotIn(chr(96) + "main" + chr(96), script)

if __name__ == "__main__":
    unittest.main(verbosity=2)
