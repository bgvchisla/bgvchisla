#!/usr/bin/env python3
"""Apply one shared 14-minute cooldown to scheduled and manual news runs."""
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
    """Skip only after a recent successful run; retry after failures."""
    now = now or datetime.now(timezone.utc)
    previous = next(
        (run for run in runs if str(run.get("databaseId", run.get("id", ""))) != str(current_run_id)),
        None,
    )
    if previous is None:
        return True, "No earlier news workflow run was found."
    if previous.get("status") in {"queued", "in_progress", "waiting", "requested", "pending"}:
        return False, f"Previous news workflow run {previous.get('status')}; avoiding duplicate queued work."
    if previous.get("conclusion") != "success":
        return True, f"Previous news workflow run concluded {previous.get('conclusion')!r}; retrying."

    completed_at = previous.get("updatedAt") or previous.get("updated_at") or previous.get("createdAt") or previous.get("created_at")
    try:
        previous_time = datetime.fromisoformat(str(completed_at).replace("Z", "+00:00"))
        if previous_time.tzinfo is None:
            previous_time = previous_time.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return True, "Previous run timestamp is missing or invalid; failing open."

    age = now - previous_time.astimezone(timezone.utc)
    if timedelta(0) <= age < MIN_REFRESH_INTERVAL:
        return False, f"Last successful news run completed {age.total_seconds():.0f}s ago; minimum interval is 14 minutes."
    return True, f"Last successful news run completed {age.total_seconds():.0f}s ago; refresh is due."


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
            "--branch", "main",
            "--limit", "20",
            "--json", "databaseId,createdAt,updatedAt,conclusion,status,event",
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
            output.write(f"run={'true' if should_run else 'false'}\n")
    else:
        print("GITHUB_OUTPUT is unavailable; refresh decision is fail-open.", file=sys.stderr)
    print(f"News refresh gate: {'RUN' if should_run else 'SKIP'} — {reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
