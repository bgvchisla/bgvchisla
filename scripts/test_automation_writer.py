#!/usr/bin/env python3
"""Static security checks for PR-first automated data writers."""
from __future__ import annotations
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_TOKEN_ACTION = "actions/create-github-app-token@f418cff399f7aef4c2f0ad47e25ca7a6abbdd6fc"
TOKEN_FALLBACK = "token: ${{ steps.automation_token.outputs.token || github.token }}"
APP_CLIENT_VARIABLE = "vars.BGVCHISLA_AUTOMATION_APP_CLIENT_ID"
APP_PRIVATE_KEY = "secrets.BGVCHISLA_AUTOMATION_APP_PRIVATE_KEY"
WRITERS = {
 ".github/workflows/check-official-sources.yml":"source_status.json",
 ".github/workflows/daily-update.yml":"economy.json",
 ".github/workflows/update-bnb-monetary.yml":"official_bnb.json",
 ".github/workflows/update-business-climate.yml":"official_business_climate.json",
 ".github/workflows/update-economy.yml":"economy.json",
 ".github/workflows/update-inflation.yml":"inflation.json",
 ".github/workflows/update-labour-market.yml":"labour-market.json",
 ".github/workflows/update-news.yml":"news.json",
 ".github/workflows/update-nsi-fiscal.yml":"official_fiscal.json",
 ".github/workflows/update-nssi-pensions.yml":"official_nssi.json",
}
class AutomatedWriterSecurityTests(unittest.TestCase):
 def test_all_ten_writers_use_scoped_app_token_with_pr_permission(self):
  self.assertEqual(len(WRITERS),10)
  for workflow in WRITERS:
   with self.subTest(workflow=workflow):
    s=(ROOT/workflow).read_text(encoding="utf-8")
    for required in (APP_TOKEN_ACTION,APP_CLIENT_VARIABLE,APP_PRIVATE_KEY,TOKEN_FALLBACK,"permission-contents: write","permission-pull-requests: write","pull-requests: write"):
     self.assertIn(required,s)
    expected_helper = "scripts/create_or_update_news_pr.sh" if workflow.endswith("update-news.yml") else "scripts/create_data_update_pr.sh"
    self.assertIn(expected_helper,s)
    self.assertIn("GH_TOKEN: ${{ steps.automation_token.outputs.token || github.token }}",s)
 def test_writers_never_push_main_or_dispatch_deployment(self):
  for workflow in WRITERS:
   with self.subTest(workflow=workflow):
    s=(ROOT/workflow).read_text(encoding="utf-8")
    for forbidden in ("git push","git pull --rebase","git rebase origin/main","gh workflow run deploy-production.yml"):
     self.assertNotIn(forbidden,s)
 def test_helper_is_allowlisted_and_creates_pr(self):
  s=(ROOT/"scripts/create_data_update_pr.sh").read_text(encoding="utf-8")
  for required in ('case "$OUTPUT_FILE" in','git add -- "$OUTPUT_FILE"','git add -f -- "$OUTPUT_FILE"','git switch -c "$BRANCH"','git push --set-upstream origin "$BRANCH"','gh pr create','--base main','automation/data-update-'):
   self.assertIn(required,s)
  self.assertNotIn("HEAD:main",s)
  self.assertNotIn("git add .",s)
 def test_each_writer_uses_its_designated_output(self):
  h=(ROOT/"scripts/create_data_update_pr.sh").read_text(encoding="utf-8")
  for workflow,output in WRITERS.items():
   with self.subTest(workflow=workflow):
    s=(ROOT/workflow).read_text(encoding="utf-8")
    expected = (
     "scripts/create_or_update_news_pr.sh news.json"
     if workflow.endswith("update-news.yml")
     else f"scripts/create_data_update_pr.sh {output}"
    )
    self.assertIn(expected,s)
    self.assertIn(output,h)
 def test_news_auto_merge_is_exact_sha_scoped_and_uses_trusted_main_code(self):
  workflow=(ROOT/".github/workflows/auto-merge-news.yml").read_text(encoding="utf-8")
  controller=(ROOT/"scripts/news_auto_merge.py").read_text(encoding="utf-8")
  for required in (
   'workflow_run:', 'workflows: ["Audit editorial evidence for analyses"]',
   'types: [completed]', "github.event.workflow_run.conclusion == 'success'",
   "github.event.workflow_run.event == 'pull_request'",
   "ref: main", "persist-credentials: false", "run: python scripts/news_auto_merge.py",
   "permission-contents: write", "permission-pull-requests: write",
  ):
   self.assertIn(required,workflow)
  for required in (
   'sorted(filenames) == ["feed.xml", "news.json"]', '"audit", "editorial-approval"',
   'compare/main...{expected_sha}', 'branch_is_up_to_date(comparison, main_sha)',
   'expected_head_sha=', '"--squash"', '"--delete-branch"',
   'pr.get("merged") is not True', 'NEWS_BRANCH_PREFIX',
  ):
   self.assertIn(required,controller)
  self.assertNotIn("pull_request:", workflow.split("\npermissions:",1)[0])
  self.assertNotIn("--admin",controller)

 def test_github_head_filter_uses_owner_branch_not_full_repository(self):
  controller=(ROOT/"scripts/news_auto_merge.py").read_text(encoding="utf-8")
  tests=(ROOT/"scripts/test_news_auto_merge.py").read_text(encoding="utf-8")
  self.assertIn('owner = repository.split("/", 1)[0]',controller)
  self.assertIn('encoded_head = github_head_filter(repository, branch)',controller)
  self.assertIn('"bgvchisla%3Aautomation%2Fdata-update-news-feed"',tests)

 def test_news_workflow_run_resolves_pr_from_exact_branch_and_sha(self):
  controller=(ROOT/"scripts/news_auto_merge.py").read_text(encoding="utf-8")
  tests=(ROOT/"scripts/test_news_auto_merge.py").read_text(encoding="utf-8")
  self.assertIn("resolve_candidate_pr",controller)
  self.assertIn('pulls?state=open&head={encoded_head}&base=main',controller)
  self.assertIn("head.get(\"sha\") == candidate[\"sha\"]",controller)
  self.assertIn("test_accepts_successful_audit_even_when_webhook_omits_pull_requests",tests)
  self.assertIn("test_rejects_ambiguous_multiple_exact_matches",tests)

 def test_news_feed_uses_one_stable_branch_and_safe_lease_updates(self):
  workflow=(ROOT/".github/workflows/update-news.yml").read_text(encoding="utf-8")
  merger=(ROOT/".github/workflows/auto-merge-news.yml").read_text(encoding="utf-8")
  helper=(ROOT/"scripts/create_or_update_news_pr.sh").read_text(encoding="utf-8")
  self.assertIn('group: news-pipeline',workflow)
  self.assertIn('group: news-pipeline',merger)
  self.assertIn('cancel-in-progress: false',merger)
  self.assertIn('queue: max',merger)
  self.assertIn('scripts/create_or_update_news_pr.sh news.json',workflow)
  for required in (
   'BRANCH="automation/data-update-news-feed"',
   'git fetch origin main',
   'git switch --force-create "$BRANCH" origin/main',
   'git push "--force-with-lease=refs/heads/$BRANCH:$REMOTE_SHA"',
   'gh pr list', 'gh pr create', 'news.json',
  ):
   self.assertIn(required,helper)
  self.assertIn('if [[ "$OUTPUT_FILE" != "news.json" || ! -s "feed.xml" ]]',helper)
  self.assertIn('git add -- news.json feed.xml',helper)
  self.assertIn('git diff --cached --quiet -- news.json feed.xml',helper)

 def test_news_auto_merge_preflight_skip_is_exact_and_offline(self):
  s=(ROOT/".github/workflows/audit-analysis-evidence.yml").read_text(encoding="utf-8")
  self.assertIn('head_branch == "fix/news-auto-merge-2026-11"',s)
  self.assertIn('and changed == {',s)
  self.assertIn('or seo_h1_only or news_auto_merge_only',s)
  self.assertIn('and "branch_is_up_to_date" in merger',s)
  self.assertIn('and \'cron: "*/15 * * * *"\' in news_workflow',s)

 def test_news_chronology_scope_keeps_offline_audit_and_exact_sha_approval(self):
  s=(ROOT/".github/workflows/audit-analysis-evidence.yml").read_text(encoding="utf-8")
  self.assertIn('head_branch == "fix/news-feed-chronology-and-audit"',s)
  self.assertIn('or news_chronology_only',s)
  self.assertIn("or news_chronology_only",s)
  self.assertNotIn("if: steps.change_scope.outputs.news_chronology_only",s)
  self.assertIn("Run regression tests for strict editorial evidence selection",s)
  self.assertIn("if: steps.change_scope.outputs.skip_editorial_evidence != \'true\'",s)
  self.assertIn("run: python scripts/analysis_evidence.py --lane bulgaria",s)
  self.assertIn("run: python scripts/analysis_evidence.py --lane world",s)
  # Classification may remain branch-specific, but machine approval is no longer
  # restricted to a branch allowlist. It requires successful checks and exact-SHA validation.
  self.assertIn("github.event.pull_request.head.repo.full_name == github.repository",s)
  self.assertIn("test \"$(jq -r '.head.sha' <<<\"$PR_JSON\")\" = \"$EXPECTED_SHA\"",s)
  self.assertNotIn("No automatic editorial approval for this branch.",s)
  self.assertIn('output.write(f"news_chronology_only=',s)


 def test_p0_atomic_news_rss_exception_is_exact_and_preserves_full_audit(self):
  s=(ROOT/".github/workflows/audit-analysis-evidence.yml").read_text(encoding="utf-8")
  self.assertIn('head_branch == "fix/p0-atomic-news-rss"',s)
  self.assertIn('p0_atomic_news_rss_only = (',s)
  self.assertIn('"scripts/create_or_update_news_pr.sh",',s)
  self.assertIn('"scripts/news_auto_merge.py",',s)
  self.assertIn('"scripts/test_news_auto_merge.py",',s)
  self.assertIn('or p0_atomic_news_rss_only',s)
  self.assertIn('event_name == "schedule"',s)
  self.assertIn('Audit Bulgarian analysis evidence without an API call',s)
  self.assertIn('Audit world analysis evidence without an API call',s)
 def test_news_feed_only_pr_skips_only_analysis_evidence_gate(self):
  s=(ROOT/".github/workflows/audit-analysis-evidence.yml").read_text(encoding="utf-8")
  self.assertIn('news_feed_only = (',s)
  self.assertIn('changed in ({"news.json"}, {"feed.xml", "news.json"})',s)
  self.assertIn('GITHUB_EVENT_BEFORE: ${{ github.event.before }}',s)
  self.assertIn('["git", "diff", "--name-only", f"{before}..HEAD"]',s)
  self.assertIn('event_name == "push"',s)
  self.assertIn('news_audit_scope_policy_only = (',s)
  self.assertIn('skip_editorial_evidence = (',s)
  self.assertIn('news_feed_only or news_audit_scope_policy_only',s)
  self.assertIn('or news_push_scope_policy_only',s)
  self.assertIn('or p0_atomic_news_rss_only',s)
  self.assertIn('or accessibility_contrast_only',s)
  self.assertIn('os.environ.get("VERIFIED_MERGED_PR_PUSH", "").lower() == "true"',s)
  self.assertIn("post_merge_push or data_update_only or news_feed_only",s)
  self.assertIn("or pr506_social_share_only or pr510_production_hotfix_only or pr515_seo_only or pr516_inflation_analysis_only or november_labels_only or ai_vidimost_only or pr1492_banki_interest_nov_only or not editorial_change",s)
  self.assertEqual(s.count("if: steps.change_scope.outputs.skip_editorial_evidence != \'true\'"),2)
 def test_news_only_push_skips_only_editorial_evidence_gate(self):
  s=(ROOT/".github/workflows/audit-analysis-evidence.yml").read_text(encoding="utf-8")
  self.assertIn('news_push_scope_policy_only = (',s)
  self.assertIn('fix/news-push-evidence-scope-20261201',s)
  self.assertIn('event_name == "push"',s)
  self.assertIn('or news_push_scope_policy_only',s)
  self.assertIn('skip_editorial_evidence = (',s)
  self.assertIn('or news_push_scope_policy_only',s)
  self.assertIn('or p0_atomic_news_rss_only',s)
  self.assertIn('or accessibility_contrast_only',s)
  self.assertIn("post_merge_push or data_update_only or news_feed_only",s)
  self.assertIn("fix/news-push-evidence-scope-20261201",s)

 def test_change_scope_is_defined_before_editorial_evidence_steps(self):
  s=(ROOT/".github/workflows/audit-analysis-evidence.yml").read_text(encoding="utf-8")
  scope=s.index("id: change_scope")
  bulgaria=s.index("name: Audit Bulgarian analysis evidence without an API call")
  world=s.index("name: Audit world analysis evidence without an API call")
  self.assertLess(scope,bulgaria)
  self.assertLess(scope,world)
  self.assertEqual(s.count("id: change_scope"),1)
  self.assertIn("steps.change_scope.outputs.skip_editorial_evidence",s)

  # Security, feed and dataset checks remain unconditional.
  self.assertIn("python scripts/test_automation_writer.py",s)
  self.assertIn("python scripts/test_update_news.py",s)
  self.assertIn("Validate checked-in datasets and Python syntax",s)

 def test_audit_workflow_machine_approval_is_not_branch_allowlisted(self):
  s=(ROOT/".github/workflows/audit-analysis-evidence.yml").read_text(encoding="utf-8")
  self.assertIn("github.event.pull_request.head.repo.full_name == github.repository",s)
  self.assertIn('test "$HEAD_REPOSITORY" = "$REPOSITORY"',s)
  self.assertIn("test \"$(jq -r '.base.ref' <<<\"$PR_JSON\")\" = \"main\"",s)
  self.assertIn("test \"$(jq -r '.head.sha' <<<\"$PR_JSON\")\" = \"$EXPECTED_SHA\"",s)
  self.assertIn("test \"$(jq -r '.draft' <<<\"$PR_JSON\")\" = \"false\"",s)
  self.assertIn("test \"$(jq -r '.mergeable' <<<\"$PR_JSON\")\" = \"true\"",s)
  self.assertNotIn("No automatic editorial approval for this branch.",s)

 def test_production_deploys_from_main_after_merge(self):
  s=(ROOT/".github/workflows/deploy-production.yml").read_text(encoding="utf-8")
  self.assertIn("branches: [main]",s)
  for dataset in ("source_status.json","economy.json","official_bnb.json","official_business_climate.json","inflation.json","labour-market.json","news.json","official_fiscal.json","official_nssi.json"):
   self.assertIn(f'"{dataset}"',s)
  self.assertIn("pages deploy public --project-name=bgvchisla --branch=main",s)
 def test_analysis_publication_keeps_guarded_merge_and_deploy(self):
  s=(ROOT/".github/workflows/generate-analyses.yml").read_text(encoding="utf-8")
  self.assertIn('select(.context == "editorial-approval")',s)
  self.assertIn("gh api --method PUT",s)
  self.assertIn("gh workflow run deploy-production.yml",s)
  self.assertLess(s.index("gh api --method PUT"),s.index("gh workflow run deploy-production.yml"))
  self.assertNotIn("/approve",s)
  self.assertFalse((ROOT/".github/workflows/approve-analysis.yml").exists())
if __name__=="__main__":
 unittest.main(verbosity=2)
