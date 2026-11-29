#!/usr/bin/env python3
"""Regression tests for guarded automatic publication of news updates."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from news_auto_merge import (
    candidate_from_event,
    is_eligible_news_pr,
    branch_is_up_to_date,
    required_checks_succeeded,
)


REPOSITORY = "bgvchisla/bgvchisla"
SHA = "a" * 40
BRANCH = "automation/data-update-news-feed"


def audit_event(**overrides):
    run = {
        "name": "Audit editorial evidence for analyses",
        "event": "pull_request",
        "conclusion": "success",
        "head_branch": BRANCH,
        "head_sha": SHA,
        "pull_requests": [
            {
                "number": 175,
                "head": {
                    "ref": BRANCH,
                    "sha": SHA,
                    "repo": {"full_name": REPOSITORY},
                },
            }
        ],
    }
    run.update(overrides)
    return {"workflow_run": run}


def eligible_pr(**overrides):
    pr = {
        "state": "open",
        "draft": False,
        "title": "Update Bulgarian and international news",
        "base": {"ref": "main", "sha": "b" * 40},
        "head": {
            "ref": BRANCH,
            "sha": SHA,
            "repo": {"full_name": REPOSITORY},
        },
        "mergeable": True,
    }
    pr.update(overrides)
    return pr


def successful_checks():
    return [
        {
            "name": "audit",
            "head_sha": SHA,
            "status": "completed",
            "conclusion": "success",
            "completed_at": "2026-11-29T18:00:00Z",
        },
        {
            "name": "editorial-approval",
            "head_sha": SHA,
            "status": "completed",
            "conclusion": "success",
            "completed_at": "2026-11-29T18:00:01Z",
        },
    ]


class CandidateSelectionTests(unittest.TestCase):
    def test_accepts_only_successful_internal_news_audit(self):
        candidate = candidate_from_event(audit_event(), REPOSITORY)
        self.assertEqual(
            candidate,
            {"number": 175, "sha": SHA, "branch": BRANCH},
        )

    def test_rejects_failed_or_unrelated_workflow_runs(self):
        for overrides in (
            {"conclusion": "failure"},
            {"event": "schedule"},
            {"name": "Update institutional news feeds"},
        ):
            with self.subTest(overrides=overrides):
                self.assertIsNone(
                    candidate_from_event(audit_event(**overrides), REPOSITORY)
                )

    def test_rejects_forks_wrong_branches_and_ambiguous_pr_events(self):
        forked = audit_event()
        forked["workflow_run"]["pull_requests"][0]["head"]["repo"]["full_name"] = "someone/fork"
        wrong_branch = audit_event()
        wrong_branch["workflow_run"]["head_branch"] = "fix/unrelated"
        multiple = audit_event()
        multiple["workflow_run"]["pull_requests"].append(
            multiple["workflow_run"]["pull_requests"][0]
        )
        for event in (forked, wrong_branch, multiple):
            with self.subTest(event=event):
                self.assertIsNone(candidate_from_event(event, REPOSITORY))


class PRScopeTests(unittest.TestCase):
    def test_accepts_only_the_single_news_json_change(self):
        candidate = candidate_from_event(audit_event(), REPOSITORY)
        self.assertTrue(
            is_eligible_news_pr(eligible_pr(), ["news.json"], REPOSITORY, candidate)
        )

    def test_rejects_any_other_changed_file_or_wrong_pr_state(self):
        candidate = candidate_from_event(audit_event(), REPOSITORY)
        cases = [
            (eligible_pr(), ["news.json", "index.html"]),
            (eligible_pr(), ["official_fiscal.json"]),
            (eligible_pr(state="closed"), ["news.json"]),
            (eligible_pr(draft=True), ["news.json"]),
            (eligible_pr(title="Fix unrelated issue"), ["news.json"]),
            (eligible_pr(head={"ref": BRANCH, "sha": "c" * 40, "repo": {"full_name": REPOSITORY}}), ["news.json"]),
            (eligible_pr(head={"ref": BRANCH, "sha": SHA, "repo": {"full_name": "someone/fork"}}), ["news.json"]),
            (eligible_pr(base={"ref": "develop", "sha": "b" * 40}), ["news.json"]),
        ]
        for pr, filenames in cases:
            with self.subTest(pr=pr, filenames=filenames):
                self.assertFalse(
                    is_eligible_news_pr(pr, filenames, REPOSITORY, candidate)
                )


class BranchFreshnessTests(unittest.TestCase):
    def test_requires_current_main_to_be_an_ancestor_of_the_pr_head(self):
        current_main = "b" * 40
        self.assertTrue(
            branch_is_up_to_date(
                {"behind_by": 0, "base_commit": {"sha": current_main}},
                current_main,
            )
        )
        self.assertFalse(
            branch_is_up_to_date(
                {"behind_by": 2, "base_commit": {"sha": current_main}},
                current_main,
            )
        )
        self.assertFalse(
            branch_is_up_to_date(
                {"behind_by": 0, "base_commit": {"sha": "c" * 40}},
                current_main,
            )
        )


class RequiredCheckTests(unittest.TestCase):
    def test_requires_both_successful_checks_for_exact_sha(self):
        self.assertTrue(required_checks_succeeded(successful_checks(), SHA))

    def test_missing_wrong_sha_or_incomplete_check_blocks_merge(self):
        checks = successful_checks()
        cases = [
            checks[:1],
            [{**checks[0], "head_sha": "c" * 40}, checks[1]],
            [{**checks[1], "conclusion": "failure"}, checks[0]],
            [{**checks[0], "status": "in_progress"}, checks[1]],
        ]
        for sample in cases:
            with self.subTest(sample=sample):
                self.assertFalse(required_checks_succeeded(sample, SHA))

    def test_latest_failed_rerun_overrides_an_older_success(self):
        checks = successful_checks() + [
            {
                "name": "audit",
                "head_sha": SHA,
                "status": "completed",
                "conclusion": "failure",
                "started_at": "2026-11-29T18:01:00Z",
                "completed_at": "2026-11-29T18:01:30Z",
            }
        ]
        self.assertFalse(required_checks_succeeded(checks, SHA))


if __name__ == "__main__":
    unittest.main(verbosity=2)
