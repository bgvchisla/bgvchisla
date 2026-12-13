#!/usr/bin/env python3
"""Guarded auto-merge for the generated RSS-only PR.

Runs from trusted main after the independent PR audit. Never checks out PR code.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from urllib.parse import quote
from typing import Any

AUDIT_WORKFLOW_NAMES = {"Audit editorial evidence for analyses", "Refresh RSS feed"}
RSS_BRANCH = "automation/rss-feed"
RSS_PR_TITLE = "Refresh RSS feed"
REQUIRED_CHECKS = ("audit", "editorial-approval", "validate-rss-pr")


def gh_json(*args: str) -> Any:
    result = subprocess.run(["gh", "api", *args], check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def main() -> int:
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    event_path = os.environ.get("GITHUB_EVENT_PATH", "")
    if not repository or not event_path:
        raise RuntimeError("Missing GitHub event context.")

    with open(event_path, encoding="utf-8") as file:
        event = json.load(file)
    run = event.get("workflow_run") or {}
    if (
        run.get("name") not in AUDIT_WORKFLOW_NAMES
        or run.get("event") != "pull_request"
        or run.get("conclusion") != "success"
        or run.get("head_branch") != RSS_BRANCH
    ):
        print("No eligible RSS audit event.")
        return 0

    expected_sha = run.get("head_sha", "")
    if len(expected_sha) != 40:
        print("Invalid audit SHA; refusing to merge.")
        return 0

    owner = repository.split("/", 1)[0]
    head_filter = quote(f"{owner}:{RSS_BRANCH}", safe="")
    prs = gh_json(
        f"repos/{repository}/pulls?state=open&head={head_filter}&base=main&per_page=100"
    )
    matches = []
    for item in prs:
        head = item.get("head") or {}
        base = item.get("base") or {}
        head_repo = head.get("repo") or {}
        if (
            item.get("state") == "open"
            and base.get("ref") == "main"
            and head_repo.get("full_name") == repository
            and head.get("ref") == RSS_BRANCH
            and head.get("sha") == expected_sha
        ):
            matches.append(item)
    if len(matches) != 1:
        print("No unique open PR matches the exact RSS branch and audit SHA.")
        return 0

    number = matches[0]["number"]
    pr = gh_json(f"repos/{repository}/pulls/{number}")
    # GitHub may temporarily return mergeable=null while calculating the merge.
    import time
    for _ in range(6):
        pr = gh_json(f"repos/{repository}/pulls/{number}")
        if pr.get("mergeable") is not None:
            break
        time.sleep(5)
    files = gh_json(f"repos/{repository}/pulls/{number}/files?per_page=100")
    filenames = sorted(item.get("filename", "") for item in files if isinstance(item, dict))
    head = pr.get("head") or {}
    base = pr.get("base") or {}
    head_repo = head.get("repo") or {}

    if not (
        pr.get("state") == "open"
        and pr.get("draft") is False
        and pr.get("title") == RSS_PR_TITLE
        and base.get("ref") == "main"
        and head_repo.get("full_name") == repository
        and head.get("ref") == RSS_BRANCH
        and head.get("sha") == expected_sha
        and filenames == ["feed.xml"]
    ):
        print(f"PR #{number} does not meet the RSS-only eligibility rules.")
        return 0

    main_ref = gh_json(f"repos/{repository}/git/ref/heads/main")
    main_sha = (main_ref.get("object") or {}).get("sha")
    comparison = gh_json(f"repos/{repository}/compare/main...{expected_sha}")
    base_commit = comparison.get("base_commit") or {}
    if not main_sha or comparison.get("behind_by") != 0 or base_commit.get("sha") != main_sha:
        print("RSS PR is behind main; leaving it open for a fresh generation and audit.")
        return 0

    if pr.get("mergeable") is not True:
        print("RSS PR is not confirmed mergeable; leaving it open.")
        return 0

    payload = gh_json(
        f"repos/{repository}/commits/{expected_sha}/check-runs?per_page=100"
    )
    latest: dict[str, dict[str, Any]] = {}
    for check in payload.get("check_runs") or []:
        name = check.get("name")
        app = check.get("app") or {}
        if name not in REQUIRED_CHECKS or check.get("head_sha") != expected_sha or app.get("slug") != "github-actions":
            continue
        stamp = check.get("completed_at") or check.get("started_at") or ""
        if name not in latest or stamp >= (latest[name].get("completed_at") or latest[name].get("started_at") or ""):
            latest[name] = check
    if not all(
        name in latest
        and latest[name].get("status") == "completed"
        and latest[name].get("conclusion") == "success"
        for name in REQUIRED_CHECKS
    ):
        print("Required exact-SHA checks are not both successful; refusing to merge.")
        return 0

    result = subprocess.run(
        ["gh", "pr", "merge", str(number), "--squash", "--delete-branch", "--repo", repository],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(f"GitHub refused the protected RSS merge: {result.stderr.strip()}")

    merged = gh_json(f"repos/{repository}/pulls/{number}")
    if merged.get("state") != "closed" or merged.get("merged") is not True:
        raise RuntimeError(f"GitHub did not confirm RSS PR #{number} was merged.")

    print(f"Successfully merged RSS-only PR #{number} at audited SHA {expected_sha}.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
