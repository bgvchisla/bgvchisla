#!/usr/bin/env python3
"""Avoid duplicate news fetches when GitHub's 5-minute schedule is healthy.

GitHub Actions schedule delivery is best-effort. A denser, off-peak schedule
creates more recovery opportunities; this gate preserves the intended
15-minute publication cadence by skipping redundant successful schedule runs.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from typing import Any

MIN_REFRESH_INTERVAL = timedelta(minutes=14)


def should_refresh(
    runs: list[dict[str, Any]],
    current_run_id: str,
    now: datetime | None = None,
) -> tuple[bool, str]:
    """Return whether this scheduled run should fetch news.

    The newest earlier schedule run is authoritative. Failed runs are retried
    immediately; only a recent successful run activates the cooldown.
    """
    now = now or datetime.now(timezone.utc)
    previous = next(
        (run for run in runs if str(run.get("databaseId", run.get("id", ""))) != str(current_run_id)),
        None,
    )
    if previous is None:
        return True, "No earlier scheduled run was found."

    if previous.get("conclusion") != "success":
        return True, f"Previous scheduled run concluded {previous.get('conclusion')!r}; retrying."

    created_at = previous.get("createdAt") or previous.get("created_at")
    try:
        previous_time = datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))
        if previous_time.tzinfo is None:
            previous_time = previous_time.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return True, "Previous run timestamp is missing or invalid; failing open."

    age = now - previous_time.astimezone(timezone.utc)
    if timedelta(0) <= age < MIN_REFRESH_INTERVAL:
        return False, f"Last successful scheduled run was {age.total_seconds():.0f}s ago; minimum interval is 14 minutes."
    return True, f"Last successful scheduled run was {age.total_seconds():.0f}s ago; refresh is due."


def main() -> int:
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    current_run_id = os.environ.get("GITHUB_RUN_ID", "")
    output_path = os.environ.get("GITHUB_OUTPUT")
    if not repository or not current_run_id or not output_path:
        print("Missing GitHub Actions context; failing open and allowing refresh.", file=sys.stderr)
        should_run, reason = True, "GitHub Actions context unavailable."
    else:
        command = [
            "gh", "run", "list",
            "--repo", repository,
            "--workflow", "update-news.yml",
            "--event", "schedule",
            "--limit", "20",
            "--json", "databaseId,createdAt,conclusion",
        ]
        try:
            result = subprocess.run(command, check=True, capture_output=True, text=True)
            runs = json.loads(result.stdout)
            should_run, reason = should_refresh(runs, current_run_id)
        except (OSError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
            print(f"Cadence lookup failed ({exc}); failing open to avoid stale news.", file=sys.stderr)
            should_run, reason = True, "Cadence lookup unavailable; refresh allowed."

    if output_path:
        with open(output_path, "a", encoding="utf-8") as output:
            output.write(f"run={'true' if should_run else 'false'}\\n")
    print(f"News refresh gate: {'RUN' if should_run else 'SKIP'} — {reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
