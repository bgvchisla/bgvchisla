#!/usr/bin/env python3
"""Offline regression tests for the dual-provider analysis budget preflight."""
from __future__ import annotations

import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from analysis_budget_preflight import calculate_reserves, current_month_ledger, evaluate_budget


class DualProviderBudgetPreflightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = json.loads((ROOT / "analysis" / "config.json").read_text(encoding="utf-8"))

    def test_current_month_with_full_reserves_passes(self):
        now = datetime(2026, 12, 1, 7, 0, tzinfo=timezone.utc)
        result = evaluate_budget(
            self.config,
            {"month": "2026-12", "calls": 0, "spent_usd": 0},
            {"month": "2026-12", "calls": 0, "spent_usd": 0, "reserved_usd": 0},
            now,
        )
        self.assertTrue(result["allowed"], result["reasons"])
        self.assertAlmostEqual(result["openai"]["next_call_reserve_usd"], 0.00925)
        self.assertAlmostEqual(result["gemini"]["next_call_reserve_usd"], 0.48)
        self.assertAlmostEqual(result["combined_worst_case_usd"], 0.48925)

    def test_nearly_exhausted_gemini_budget_blocks_before_openai_generation(self):
        now = datetime(2026, 11, 27, 8, 0, tzinfo=timezone.utc)
        openai = {"month": "2026-11", "calls": 13, "spent_usd": 0.082473}
        gemini = {"month": "2026-11", "calls": 7, "spent_usd": 1.48622925, "reserved_usd": 0}
        result = evaluate_budget(self.config, openai, gemini, now)
        self.assertFalse(result["allowed"])
        self.assertTrue(any("Gemini" in reason for reason in result["reasons"]))
        self.assertEqual(openai["calls"], 13)
        self.assertEqual(gemini["calls"], 7)

    def test_month_rollover_treats_previous_month_ledgers_as_zero_without_mutation(self):
        now = datetime(2026, 12, 1, 7, 0, tzinfo=timezone.utc)
        openai = {"month": "2026-11", "calls": 14, "spent_usd": 0.084408}
        gemini = {"month": "2026-11", "calls": 7, "spent_usd": 1.48622925, "reserved_usd": 0}
        result = evaluate_budget(self.config, openai, gemini, now)
        self.assertTrue(result["allowed"], result["reasons"])
        self.assertEqual(result["openai"]["calls"], 0)
        self.assertEqual(result["gemini"]["calls"], 0)
        self.assertEqual(openai["calls"], 14)
        self.assertEqual(gemini["spent_usd"], 1.48622925)

    def test_january_uses_the_new_gemini_price_schedule(self):
        now = datetime(2027, 1, 1, 7, 0, tzinfo=timezone.utc)
        _, gemini_reserve = calculate_reserves(self.config, now)
        self.assertAlmostEqual(gemini_reserve, 0.96)

    def test_openai_call_limit_blocks_next_generation(self):
        now = datetime(2026, 12, 1, 7, 0, tzinfo=timezone.utc)
        result = evaluate_budget(
            self.config,
            {"month": "2026-12", "calls": 14, "spent_usd": 0},
            {"month": "2026-12", "calls": 0, "spent_usd": 0, "reserved_usd": 0},
            now,
        )
        self.assertFalse(result["allowed"])
        self.assertTrue(any("OpenAI" in reason for reason in result["reasons"]))

    def test_gemini_call_limit_blocks_independent_verification(self):
        now = datetime(2026, 12, 1, 7, 0, tzinfo=timezone.utc)
        result = evaluate_budget(
            self.config,
            {"month": "2026-12", "calls": 0, "spent_usd": 0},
            {"month": "2026-12", "calls": 10, "spent_usd": 0, "reserved_usd": 0},
            now,
        )
        self.assertFalse(result["allowed"])
        self.assertTrue(any("Gemini" in reason for reason in result["reasons"]))

    def test_combined_budget_is_checked_even_when_each_provider_budget_passes(self):
        config = dict(self.config)
        config["monthly_budget_usd"] = 10
        config["review_monthly_budget_usd"] = 10
        config["monthly_total_budget_usd"] = 0.4
        now = datetime(2026, 12, 1, 7, 0, tzinfo=timezone.utc)
        result = evaluate_budget(
            config,
            {"month": "2026-12", "calls": 0, "spent_usd": 0},
            {"month": "2026-12", "calls": 0, "spent_usd": 0, "reserved_usd": 0},
            now,
        )
        self.assertFalse(result["allowed"])
        self.assertTrue(any("общ" in reason.lower() for reason in result["reasons"]))

    def test_naive_datetime_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "timezone-aware"):
            evaluate_budget(self.config, {}, {}, datetime(2026, 12, 1, 7, 0))


if __name__ == "__main__":
    unittest.main(verbosity=2)
