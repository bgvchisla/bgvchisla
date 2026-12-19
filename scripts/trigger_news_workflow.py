#!/usr/bin/env python3
"""Dispatch the news workflow from an independent external cron service."""
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

API_VERSION = "2022-11-28"


def build_request(token, repository):
    if not token:
        raise ValueError("GITHUB_TOKEN is required (Actions: write permission).")
    if not repository or "/" not in repository:
        raise ValueError("GITHUB_REPOSITORY must be in owner/repository form.")
    payload = json.dumps({
        "ref": "main",
        "inputs": {"trigger_source": "render-cron"},
    }).encode("utf-8")
    url = f"https://api.github.com/repos/{repository}/actions/workflows/update-news.yml/dispatches"
    return Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": API_VERSION,
            "Content-Type": "application/json",
        },
    )


def main():
    token = os.environ.get("GITHUB_TOKEN", "")
    repository = os.environ.get("GITHUB_REPOSITORY", "bgvchisla/bgvchisla")
    try:
        request = build_request(token, repository)
        with urlopen(request, timeout=20) as response:
            if response.status != 204:
                raise RuntimeError(f"GitHub returned unexpected HTTP status {response.status}.")
        print(f"Accepted workflow_dispatch for {repository} (ref=main, source=render-cron).")
        return 0
    except (ValueError, HTTPError, URLError, TimeoutError, RuntimeError) as exc:
        # Never print the token or request headers.
        print(f"Could not dispatch news workflow: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
