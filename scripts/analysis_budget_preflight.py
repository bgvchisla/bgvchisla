#!/usr/bin/env python3
"""Conservative, offline budget gate for both paid analysis providers."""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def _number(value: Any, name: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid numeric budget field: {name}") from exc
    if result < 0:
        raise ValueError(f"Negative budget field: {name}")
    return result


def _integer(value: Any, name: str) -> int:
    number = _number(value, name)
    if not number.is_integer():
        raise ValueError(f"Non-integer budget field: {name}")
    return int(number)


def current_month_ledger(ledger: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Return current-month counters; never mutate or rewrite the source ledger."""
    month = now.astimezone(timezone.utc).strftime("%Y-%m")
    if ledger.get("month") != month:
        return {"month": month, "calls": 0, "spent_usd": 0.0, "reserved_usd": 0.0}
    return {
        "month": month,
        "calls": _integer(ledger.get("calls", 0), "calls"),
        "spent_usd": _number(ledger.get("spent_usd", 0), "spent_usd"),
        "reserved_usd": _number(ledger.get("reserved_usd", 0), "reserved_usd"),
    }


def calculate_reserves(config: dict[str, Any], now: datetime) -> tuple[float, float]:
    """Mirror the configured worst-case reservations used by the two providers."""
    openai_reserve = (
        _number(config["maximum_prompt_characters"], "maximum_prompt_characters")
        * _number(config["input_usd_per_million"], "input_usd_per_million")
        + _number(config["max_output_tokens"], "max_output_tokens")
        * _number(config["output_usd_per_million"], "output_usd_per_million")
    ) / 1_000_000

    if now.date() < date(2027, 1, 1):
        input_price = _number(
            config["review_input_usd_per_million_until_2026_12_31"],
            "review_input_usd_per_million_until_2026_12_31",
        )
        output_price = _number(
            config["review_output_usd_per_million_until_2026_12_31"],
            "review_output_usd_per_million_until_2026_12_31",
        )
    else:
        input_price = _number(
            config["review_input_usd_per_million_from_2027_01_01"],
            "review_input_usd_per_million_from_2027_01_01",
        )
        output_price = _number(
            config["review_output_usd_per_million_from_2027_01_01"],
            "review_output_usd_per_million_from_2027_01_01",
        )
    gemini_reserve = (
        _number(config["maximum_review_input_tokens"], "maximum_review_input_tokens")
        * input_price
        + _number(config["maximum_review_output_tokens"], "maximum_review_output_tokens")
        * output_price
    ) / 1_000_000
    return round(openai_reserve, 8), round(gemini_reserve, 8)


def evaluate_budget(
    config: dict[str, Any],
    openai_ledger: dict[str, Any],
    gemini_ledger: dict[str, Any],
    now: datetime,
) -> dict[str, Any]:
    """Check both paid calls and the combined worst-case reservation."""
    if now.tzinfo is None:
        raise ValueError("Budget preflight requires a timezone-aware datetime.")
    month = now.astimezone(timezone.utc).strftime("%Y-%m")
    openai = current_month_ledger(openai_ledger, now)
    gemini = current_month_ledger(gemini_ledger, now)
    openai_reserve, gemini_reserve = calculate_reserves(config, now)

    openai_call_limit = _integer(config["max_api_calls_per_month"], "max_api_calls_per_month")
    gemini_call_limit = _integer(config["max_factcheck_calls_per_month"], "max_factcheck_calls_per_month")
    openai_budget = _number(config["monthly_budget_usd"], "monthly_budget_usd")
    gemini_budget = _number(config["review_monthly_budget_usd"], "review_monthly_budget_usd")
    total_budget = _number(config["monthly_total_budget_usd"], "monthly_total_budget_usd")

    reasons: list[str] = []
    if openai["calls"] + 1 > openai_call_limit:
        reasons.append("Няма свободна OpenAI заявка за текущия месец.")
    if openai["spent_usd"] + openai_reserve > openai_budget:
        reasons.append("Резервът за OpenAI би надхвърлил отделния месечен бюджет.")
    if gemini["calls"] + 1 > gemini_call_limit:
        reasons.append("Няма свободна Gemini проверка за текущия месец.")
    if gemini["spent_usd"] + gemini["reserved_usd"] + gemini_reserve > gemini_budget:
        reasons.append("Няма достатъчен резерв за независимата Gemini проверка.")
    combined = (
        openai["spent_usd"]
        + gemini["spent_usd"]
        + gemini["reserved_usd"]
        + openai_reserve
        + gemini_reserve
    )
    if combined > total_budget:
        reasons.append("Общият резерв за двата модела би надхвърлил месечния общ бюджет.")

    return {
        "month": month,
        "allowed": not reasons,
        "reasons": reasons,
        "openai": {
            **openai,
            "limit_calls": openai_call_limit,
            "budget_usd": openai_budget,
            "next_call_reserve_usd": openai_reserve,
        },
        "gemini": {
            **gemini,
            "limit_calls": gemini_call_limit,
            "budget_usd": gemini_budget,
            "next_call_reserve_usd": gemini_reserve,
        },
        "combined_budget_usd": total_budget,
        "combined_worst_case_usd": round(combined, 8),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "analysis" / "config.json")
    parser.add_argument("--openai-ledger", type=Path, default=ROOT / "analysis" / "monthly_usage.json")
    parser.add_argument("--gemini-ledger", type=Path, default=ROOT / "analysis" / "verification_usage.json")
    args = parser.parse_args()

    config = json.loads(args.config.read_text(encoding="utf-8"))
    openai = json.loads(args.openai_ledger.read_text(encoding="utf-8"))
    gemini = json.loads(args.gemini_ledger.read_text(encoding="utf-8"))
    result = evaluate_budget(config, openai, gemini, datetime.now(timezone.utc))

    print(f"Месец: {result['month']}")
    print(
        "OpenAI: "
        f"{result['openai']['calls']}/{result['openai']['limit_calls']} заявки; "
        f"{result['openai']['spent_usd']:.8f} USD разход; "
        f"{result['openai']['next_call_reserve_usd']:.8f} USD резерв."
    )
    print(
        "Gemini: "
        f"{result['gemini']['calls']}/{result['gemini']['limit_calls']} проверки; "
        f"{result['gemini']['spent_usd']:.8f} USD разход; "
        f"{result['gemini']['reserved_usd']:.8f} USD заделен резерв; "
        f"{result['gemini']['next_call_reserve_usd']:.8f} USD следващ резерв."
    )
    print(
        f"Общ най-лош сценарий: {result['combined_worst_case_usd']:.8f} / "
        f"{result['combined_budget_usd']:.8f} USD."
    )
    if not result["allowed"]:
        for reason in result["reasons"]:
            print(f"BLOCKED: {reason}")
        return 1
    print("PASS: и двете платени заявки са предварително обезпечени с бюджет.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
