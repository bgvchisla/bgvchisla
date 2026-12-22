#!/usr/bin/env python3
"""Guarded auto-merge for validated news and official-data PRs.

This script runs from the trusted default branch after the independent
editorial-evidence workflow completes. It never checks out or executes PR code.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from urllib.parse import quote
from typing import Any

AUDIT_WORKFLOW_NAME = "Audit editorial evidence for analyses"
NEWS_PR_TITLE = "Update Bulgarian and international news"
NEWS_BRANCH_PREFIX = "automation/data-update-"
REQUIRED_CHECKS = ("audit", "editorial-approval")
# Official-data workflows each publish exactly one validated dataset through
# scripts/create_data_update_pr.sh. Before 2026-12-22 only the news PR was
# auto-merged, so validated data PRs (e.g. NSI inflation for 2026-11, PRs
# #543/#549/#557) piled up open and the site kept showing the old period.
# Map each automation PR title to the single file it may change.
OFFICIAL_DATA_PR_FILES = {
    "Check official Bulgarian data sources": "source_status.json",
    "Update official Eurostat series": "economy.json",
    "Update official BNB monetary data": "official_bnb.json",
    "Update official NSI business climate data": "official_business_climate.json",
    "Update official NSI inflation data": "inflation.json",
    "Update Employment Agency vacancy count": "labour-market.json",
    "Update official NSI monthly fiscal data": "official_fiscal.json",
    "Update official NSSI pension data": "official_nssi.json",
}


def candidate_from_event(event: dict[str, Any], repository: str) -> dict[str, Any] | None:
    """Identify a successful internal news audit by exact head branch and SHA.

    GitHub's workflow_run webhook may omit its pull_requests array even when
    the REST workflow-run resource later exposes it. Resolve the open PR by
    the exact branch/SHA through the API instead of depending on that array.
    """
    run = event.get("workflow_run") or {}
    if (
        run.get("name") != AUDIT_WORKFLOW_NAME
        or run.get("event") != "pull_request"
        or run.get("conclusion") != "success"
    ):
        return None

    sha = run.get("head_sha")
    branch = run.get("head_branch")
    if not isinstance(branch, str) or not branch.startswith(NEWS_BRANCH_PREFIX):
        return None
    if not isinstance(sha, str) or len(sha) != 40:
        return None

    return {"sha": sha, "branch": branch}


def resolve_candidate_pr(
    pull_requests: list[dict[str, Any]],
    repository: str,
    candidate: dict[str, Any],
) -> dict[str, Any] | None:
    """Find exactly one open main PR for the event's internal branch and SHA."""
    matches = []
    for pr in pull_requests:
        head = pr.get("head") or {}
        base = pr.get("base") or {}
        head_repo = head.get("repo") or {}
        if (
            pr.get("state") == "open"
            and base.get("ref") == "main"
            and head_repo.get("full_name") == repository
            and head.get("ref") == candidate["branch"]
            and head.get("sha") == candidate["sha"]
        ):
            matches.append(pr)
    return matches[0] if len(matches) == 1 else None


def is_eligible_news_pr(
    pr: dict[str, Any],
    filenames: list[str],
    repository: str,
    candidate: dict[str, Any],
) -> bool:
    """Require an internal automation PR with an exact approved file scope.

    Either the atomic news PR (news.json + feed.xml) or an official-data PR
    changing exactly the one dataset file mapped to its title.
    """
    head = pr.get("head") or {}
    base = pr.get("base") or {}
    head_repo = head.get("repo") or {}
    title = pr.get("title")
    if title == NEWS_PR_TITLE:
        scope_ok = sorted(filenames) == ["feed.xml", "news.json"]
    elif title in OFFICIAL_DATA_PR_FILES:
        scope_ok = list(filenames) == [OFFICIAL_DATA_PR_FILES[title]]
    else:
        scope_ok = False
    return (
        pr.get("state") == "open"
        and pr.get("draft") is False
        and scope_ok
        and base.get("ref") == "main"
        and head_repo.get("full_name") == repository
        and head.get("ref") == candidate["branch"]
        and head.get("sha") == candidate["sha"]
        and candidate["branch"].startswith(NEWS_BRANCH_PREFIX)
    )


def branch_is_up_to_date(comparison: dict[str, Any], expected_main_sha: str) -> bool:
    """Confirm the current main commit is an ancestor of the exact PR head."""
    base_commit = comparison.get("base_commit") or {}
    return (
        comparison.get("behind_by") == 0
        and base_commit.get("sha") == expected_main_sha
    )


def required_checks_succeeded(check_runs: list[dict[str, Any]], expected_sha: str) -> bool:
    """Use the latest exact-SHA result for each ruleset-required check."""
    latest: dict[str, dict[str, Any]] = {}
    for check in check_runs:
        name = check.get("name")
        if name not in REQUIRED_CHECKS or check.get("head_sha") != expected_sha:
            continue
        stamp = check.get("completed_at") or check.get("started_at") or ""
        previous = latest.get(name)
        previous_stamp = (
            previous.get("completed_at") or previous.get("started_at") or ""
            if previous
            else ""
        )
        if previous is None or stamp >= previous_stamp:
            latest[name] = check

    return all(
        name in latest
        and latest[name].get("status") == "completed"
        and latest[name].get("conclusion") == "success"
        for name in REQUIRED_CHECKS
    )


def github_head_filter(repository: str, branch: str) -> str:
    """Build GitHub's pulls-list head filter in owner:branch format."""
    owner = repository.split("/", 1)[0]
    if not owner or not branch:
        raise ValueError("Repository owner and branch are required.")
    return quote(f"{owner}:{branch}", safe="")


def _gh_json(*args: str) -> Any:
    result = subprocess.run(
        ["gh", "api", *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def _gh_run(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["gh", *args],
        check=check,
        capture_output=True,
        text=True,
    )


def _update_branch(repository: str, number: int, expected_sha: str) -> None:
    _gh_run(
        "api",
        "--method",
        "PUT",
        f"repos/{repository}/pulls/{number}/update-branch",
        "-f",
        f"expected_head_sha={expected_sha}",
    )
    print(
        f"PR #{number} was behind main. Requested a safe branch update; "
        "the new head must pass the audit again before merging."
    )


def _close_superseded_news_prs(
    repository: str, merged_number: int, merged_title: str = NEWS_PR_TITLE
) -> None:
    try:
        open_prs = _gh_json(
            f"repos/{repository}/pulls?state=open&per_page=100"
        )
    except Exception as exc:  # cleanup must not undo a successful publication
        print(f"WARNING: could not list superseded news PRs: {exc}", file=sys.stderr)
        return

    for old in open_prs:
        number = old.get("number")
        head = old.get("head") or {}
        branch = head.get("ref") or ""
        if (
            isinstance(number, int)
            and number < merged_number
            and old.get("title") == merged_title
            and branch.startswith(NEWS_BRANCH_PREFIX)
        ):
            result = _gh_run(
                "pr",
                "close",
                str(number),
                "--repo",
                repository,
                "--comment",
                f"Затворен автоматично: данните са заменени от успешно публикувания PR #{merged_number}.",
                "--delete-branch",
                check=False,
            )
            if result.returncode:
                print(
                    f"WARNING: could not close superseded PR #{number}: "
                    f"{result.stderr.strip()}",
                    file=sys.stderr,
                )
            else:
                print(f"Closed superseded news PR #{number}.")


def run() -> int:
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    event_path = os.environ.get("GITHUB_EVENT_PATH", "")
    if not repository or not event_path:
        raise RuntimeError("Missing GITHUB_REPOSITORY or GITHUB_EVENT_PATH.")

    with open(event_path, encoding="utf-8") as event_file:
        event = json.load(event_file)

    candidate = candidate_from_event(event, repository)
    if candidate is None:
        print("No eligible news PR in this audit completion event; nothing to do.")
        return 0

    expected_sha = candidate["sha"]
    branch = candidate["branch"]
    encoded_head = github_head_filter(repository, branch)
    pull_requests = _gh_json(
        f"repos/{repository}/pulls?state=open&head={encoded_head}&base=main&per_page=100"
    )
    pr = resolve_candidate_pr(pull_requests, repository, candidate)
    if pr is None:
        print(
            f"No single open internal news PR matches branch {branch} "
            f"and exact audit SHA {expected_sha}; refusing to merge."
        )
        return 0
    number = pr.get("number")
    if not isinstance(number, int) or number < 1:
        raise RuntimeError("The resolved news PR has no valid PR number.")
    pr = _gh_json(f"repos/{repository}/pulls/{number}")
    files_payload = _gh_json(
        f"repos/{repository}/pulls/{number}/files?per_page=100"
    )
    filenames = [
        item.get("filename", "")
        for item in files_payload
        if isinstance(item, dict)
    ]

    if not is_eligible_news_pr(pr, filenames, repository, candidate):
        print(
            f"PR #{number} does not meet the news-only eligibility rules; "
            "it will not be merged."
        )
        return 0

    main_ref = _gh_json(f"repos/{repository}/git/ref/heads/main")
    main_sha = (main_ref.get("object") or {}).get("sha")
    if not main_sha:
        raise RuntimeError("Could not resolve the current main commit.")

    comparison = _gh_json(
        f"repos/{repository}/compare/main...{expected_sha}"
    )
    if not branch_is_up_to_date(comparison, main_sha):
        _update_branch(repository, number, expected_sha)
        return 0

    if pr.get("mergeable") is not True:
        print(
            f"PR #{number} is not confirmed mergeable yet; "
            "leaving it open for the next successful audit cycle."
        )
        return 0

    checks_payload = _gh_json(
        f"repos/{repository}/commits/{expected_sha}/check-runs?per_page=100"
    )
    checks = checks_payload.get("check_runs") or []
    if not required_checks_succeeded(checks, expected_sha):
        print(
            f"PR #{number} is missing successful exact-SHA checks "
            "for audit and editorial-approval; refusing to merge."
        )
        return 0

    merge_result = _gh_run(
        "pr",
        "merge",
        str(number),
        "--squash",
        "--delete-branch",
        "--repo",
        repository,
        check=False,
    )
    if merge_result.returncode:
        # A concurrent main update can make a previously current branch stale
        # between the checks above and GitHub's protected merge operation.
        refreshed_pr = _gh_json(f"repos/{repository}/pulls/{number}")
        refreshed_main = _gh_json(f"repos/{repository}/git/ref/heads/main")
        refreshed_main_sha = (refreshed_main.get("object") or {}).get("sha")
        refreshed_head_sha = (refreshed_pr.get("head") or {}).get("sha")
        refreshed_comparison = _gh_json(
            f"repos/{repository}/compare/main...{expected_sha}"
        )
        if (
            refreshed_main_sha
            and refreshed_head_sha == expected_sha
            and not branch_is_up_to_date(refreshed_comparison, refreshed_main_sha)
        ):
            _update_branch(repository, number, expected_sha)
            return 0
        raise RuntimeError(
            f"GitHub refused the protected merge for PR #{number}: "
            f"{merge_result.stderr.strip()}"
        )

    merged_pr = _gh_json(f"repos/{repository}/pulls/{number}")
    if merged_pr.get("state") != "closed" or merged_pr.get("merged") is not True:
        raise RuntimeError(f"GitHub did not confirm that PR #{number} was merged.")

    print(
        f"Successfully merged news PR #{number} ({expected_sha}). "
        "The push to main triggers the existing production deployment workflow."
    )
    _close_superseded_news_prs(repository, number, pr.get("title") or NEWS_PR_TITLE)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(run())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
