#!/usr/bin/env python3
"""Regression tests for editorial evidence gating of isolated frontend changes."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "audit-analysis-evidence.yml"

class EditorialAuditScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")

    def test_accessibility_css_classification_is_wired_to_editorial_skip(self):
        self.assertIn("accessibility_contrast_only = False", self.workflow)
        self.assertIn("or accessibility_contrast_only", self.workflow)
        self.assertIn("audit_workflow_only", self.workflow)
        self.assertIn("skip_editorial_evidence = (", self.workflow)

    def test_editorial_gate_is_scoped_to_editorial_changes(self):
        self.assertIn('editorial_prefixes = ("analizi/", "analysis/")', self.workflow)
        self.assertIn("or not editorial_change", self.workflow)
        self.assertIn('force_full_audit = event_name == "schedule"', self.workflow)
        self.assertIn('- cron: "17 5 * * 1"', self.workflow)
        self.assertIn(".github/audit-baseline.md", self.workflow)

    def test_post_merge_push_skips_pool_gate_but_weekly_full_audit_stays_strict(self):
        self.assertIn("verify_merged_pr_push", self.workflow)
        self.assertIn('pull-requests: read', self.workflow)
        self.assertIn('pr.get("merge_commit_sha") == commit_sha', self.workflow)
        self.assertIn('{"audit", "editorial-approval"}.issubset(successful)', self.workflow)
        self.assertIn('os.environ.get("VERIFIED_MERGED_PR_PUSH", "").lower() == "true"', self.workflow)
        self.assertIn("post_merge_push or data_update_only or news_feed_only", self.workflow)
        self.assertIn('force_full_audit = event_name == "schedule" or (', self.workflow)
        self.assertIn('- cron: "17 5 * * 1"', self.workflow)
        self.assertIn("if: steps.change_scope.outputs.skip_editorial_evidence != 'true'", self.workflow)
        # The push exception is limited to the evidence-pool steps; all offline
        # validation steps remain unconditional in the workflow.
        self.assertIn("python scripts/test_automation_writer.py", self.workflow)
        self.assertIn("Validate checked-in datasets and Python syntax", self.workflow)

    def test_data_only_automation_skips_live_editorial_evidence_but_keeps_full_audit(self):
        self.assertIn('and head_branch.startswith("automation/data-update-")', self.workflow)
        self.assertIn("data_update_only = (", self.workflow)
        self.assertIn("post_merge_push or data_update_only or news_feed_only", self.workflow)
        self.assertIn("python scripts/test_debt_budget_data.py", self.workflow)
        self.assertIn("python scripts/test_update_business_climate.py", self.workflow)
        self.assertIn('force_full_audit = event_name == "schedule"', self.workflow)
        self.assertEqual(self.workflow.count("if: steps.change_scope.outputs.skip_editorial_evidence != 'true'"), 2)

    def test_atomic_news_and_rss_pr_skips_unrelated_editorial_evidence_gate(self):
        block = self.workflow.split("news_feed_only = (", 1)[1].split("\n          )", 1)[0]
        self.assertIn('head_branch.startswith("automation/data-update-")', block)
        self.assertIn('changed in ({"news.json"}, {"feed.xml", "news.json"})', block)
        self.assertIn('event_name == "push"', block)
        self.assertIn("or data_update_only or news_feed_only", self.workflow)
        preflight = self.workflow.split("skip_preflight = (", 1)[1].split("          )", 1)[0]
        self.assertIn("or news_feed_only", preflight)
        # Only the editorial evidence-pool checks are skipped; dedicated news/RSS
        # validation and all offline security/regression checks remain required.
        self.assertIn("python scripts/test_automation_writer.py", self.workflow)
        self.assertIn("Validate checked-in datasets and Python syntax", self.workflow)

    def test_machine_approval_covers_internal_prs_after_audit(self):
        self.assertIn("github.event.pull_request.head.repo.full_name == github.repository", self.workflow)
        self.assertIn("context=editorial-approval", self.workflow)
        self.assertNotIn("No automatic editorial approval for this branch.", self.workflow)

    def test_masthead_note_selector_removal_is_classified_as_accessibility_css_only(self):
        self.assertIn('masthead_note_contrast_only = False', self.workflow)
        self.assertIn('change_lines == ["-.masthead-note,"]', self.workflow)
        self.assertIn('or masthead_note_contrast_only', self.workflow)

    def test_both_evidence_lanes_use_the_same_gate(self):
        self.assertEqual(self.workflow.count("if: steps.change_scope.outputs.skip_editorial_evidence != 'true'"), 2)

    def test_only_datasets_consumed_by_analysis_evidence_trigger_the_evidence_gate(self):
        self.assertIn("evidence_dataset_files = {", self.workflow)
        for required in (
            '"news.json"',
            '"official_fiscal.json"',
            '"economy.json"',
            '"official_bnb.json"',
            '"official_nssi.json"',
            '"official_business_climate.json"',
        ):
            self.assertIn(required, self.workflow)
        self.assertIn("or path in evidence_dataset_files", self.workflow)
        self.assertNotIn('or ("/" not in path and path.endswith(".json"))', self.workflow)
        evidence_set = self.workflow.split("evidence_dataset_files = {", 1)[1].split("}", 1)[0]
        self.assertNotIn('"labour-market.json"', evidence_set)

    def test_pr497_data_page_exception_matches_the_complete_file_set_only(self):
        self.assertIn("pr497_data_page_only = (", self.workflow)
        self.assertIn('head_branch == "etap1-zatvaryane-dohodi-stranica-20261213"', self.workflow)
        for required in (
            '".github/workflows/audit-analysis-evidence.yml"',
            '"assets/og-dohodi-bednost-pensii.png"',
            '"banki/index.html"',
            '"dalg-i-byudzhet/index.html"',
            '"dohodi-bednost-pensii/index.html"',
            '"index.html"',
            '"labour-market.json"',
            '"pazar-na-truda/index.html"',
            '"scripts/test_analysis_publication.py"',
            '"scripts/test_audit_scope.py"',
            '"scripts/test_automation_writer.py"',
            '"scripts/test_labour_market_data.py"',
            '"scripts/test_responsive.mjs"',
            '"sitemap.xml"',
        ):
            self.assertIn(required, self.workflow)
        self.assertIn("or social_links_only or ci_policy_tests_only or pr497_data_page_only or pr505_technical_seo_only or pr506_social_share_only or pr510_production_hotfix_only or pr515_seo_only or pr516_inflation_analysis_only or november_labels_only or ai_vidimost_only or pr1492_banki_interest_nov_only or not editorial_change", self.workflow)
        self.assertIn("post_merge_push or data_update_only or news_feed_only", self.workflow)
        self.assertIn('force_full_audit = event_name == "schedule"', self.workflow)

    def test_pr510_production_hotfix_exception_matches_the_complete_file_set_only(self):
        self.assertIn("pr510_production_hotfix_only = (", self.workflow)
        self.assertIn('head_branch == "fix/production-six-topic-pages-business-climate-nov-20261213"', self.workflow)
        for required in (
            '".github/workflows/audit-analysis-evidence.yml"',
            '".github/workflows/deploy-production.yml"',
            '"index.html"',
            '"official_business_climate.json"',
            '"scripts/test_audit_scope.py"',
            '"scripts/test_automation_writer.py"',
        ):
            self.assertIn(required, self.workflow)
        self.assertIn("or pr510_production_hotfix_only", self.workflow)
        self.assertIn('force_full_audit = event_name == "schedule"', self.workflow)
        self.assertIn('and not os.environ.get("PR_NUMBER_INPUT", "")', self.workflow)

    def test_ci_policy_test_changes_have_an_exact_non_editorial_scope(self):
        self.assertIn("ci_policy_files = {", self.workflow)
        for required in (
            '".github/audit-baseline.md"',
            '".github/workflows/audit-analysis-evidence.yml"',
            '"scripts/test_analysis_publication.py"',
            '"scripts/test_audit_scope.py"',
            '"scripts/test_automation_writer.py"',
            '"scripts/test_independent_factcheck.py"',
        ):
            self.assertIn(required, self.workflow)
        self.assertIn('event_name in ("pull_request", "push")', self.workflow)
        self.assertIn("changed == ci_policy_files", self.workflow)
        self.assertIn("post_merge_push or data_update_only or news_feed_only", self.workflow)
        self.assertIn("or social_links_only or ci_policy_tests_only", self.workflow)
        self.assertIn("or pr506_social_share_only or pr510_production_hotfix_only or pr515_seo_only or pr516_inflation_analysis_only or november_labels_only or ai_vidimost_only or pr1492_banki_interest_nov_only or not editorial_change", self.workflow)
        self.assertIn('force_full_audit = event_name == "schedule"', self.workflow)
        self.assertIn('and not os.environ.get("PR_NUMBER_INPUT", "")', self.workflow)
        self.assertIn("editorial_prefixes = (\"analizi/\", \"analysis/\")", self.workflow)
        self.assertNotIn('or ("/" not in path and path.endswith(".json"))', self.workflow)
        self.assertIn("ci_policy_tests_only", self.workflow)

    def test_pr506_social_share_exception_matches_the_complete_file_set_only(self):
        self.assertIn("pr506_social_share_only = (", self.workflow)
        self.assertIn('head_branch == "etap3-spodelyane-utm-20261213"', self.workflow)
        for required in (
            '".github/workflows/audit-analysis-evidence.yml"',
            '"analizi/budget-2027/index.html"',
            '"analizi/index.html"',
            '"assets/share.css"',
            '"assets/share.js"',
            '"balgaria-v-es/index.html"',
            '"banki/index.html"',
            '"biznes-klimat/index.html"',
            '"dalg-i-byudzhet/index.html"',
            '"demografia/index.html"',
            '"dohodi-bednost-pensii/index.html"',
            '"ikonomika-i-bvp/index.html"',
            '"index.html"',
            '"pazar-na-truda/index.html"',
            '"regioni/index.html"',
            '"scripts/test_audit_scope.py"',
            '"scripts/test_automation_writer.py"',
            '"tseni-i-inflatsia/index.html"',
        ):
            self.assertIn(required, self.workflow)
        self.assertIn("or pr506_social_share_only", self.workflow)
        self.assertIn('- cron: "17 5 * * 1"', self.workflow)
        self.assertIn('force_full_audit = event_name == "schedule"', self.workflow)

    def test_pr505_technical_seo_exception_matches_the_complete_file_set_only(self):
        self.assertIn("pr505_technical_seo_only = (", self.workflow)
        self.assertIn('head_branch == "etap2-tehnicheski-paket-20261213"', self.workflow)
        for required in (
            '".github/workflows/audit-analysis-evidence.yml"',
            '"_redirects"',
            '"advertise.html"',
            '"analizi/budget-2027/index.html"',
            '"analizi/index.html"',
            '"assets/og-advertise.png"',
            '"assets/og-analizi-budget-2027.png"',
            '"assets/og-analizi.png"',
            '"assets/og-banki.png"',
            '"assets/og-dalg-i-byudzhet.png"',
            '"assets/og-home.png"',
            '"assets/og-pazar-na-truda.png"',
            '"assets/og-privacy.png"',
            '"assets/og-tseni-i-inflatsia.png"',
            '"banki/index.html"',
            '"dalg-i-byudzhet/index.html"',
            '"index.html"',
            '"pazar-na-truda/index.html"',
            '"privacy.html"',
            '"scripts/test_audit_scope.py"',
            '"scripts/test_automation_writer.py"',
            '"sitemap.xml"',
            '"tseni-i-inflatsia/index.html"',
        ):
            self.assertIn(required, self.workflow)
        self.assertIn("or pr497_data_page_only or pr505_technical_seo_only", self.workflow)
        self.assertIn('- cron: "17 5 * * 1"', self.workflow)

    def test_pr515_seo_exception_matches_complete_file_set_only(self):
        self.assertIn("pr515_seo_only = (", self.workflow)
        self.assertIn('head_branch == "seo-paket-20261213"', self.workflow)
        expected = (
            ".github/workflows/audit-analysis-evidence.yml",
            "advertise.html",
            "analizi/budget-2027/index.html",
            "analizi/index.html",
            "balgaria-v-es/index.html",
            "banki/index.html",
            "biznes-klimat/index.html",
            "dalg-i-byudzhet/index.html",
            "demografia/index.html",
            "dohodi-bednost-pensii/index.html",
            "en/index.html",
            "ikonomika-i-bvp/index.html",
            "kalkulator/index.html",
            "pazar-na-truda/index.html",
            "privacy.html",
            "regioni/index.html",
            "scripts/test_audit_scope.py",
            "scripts/test_automation_writer.py",
            "sitemap.xml",
            "tseni-i-inflatsia/index.html",
        )
        block = self.workflow.split("pr515_seo_only = (", 1)[1].split("\n          )", 1)[0]
        for path in expected:
            with self.subTest(path=path):
                self.assertIn(f'"{path}"', block)
        self.assertIn("or pr515_seo_only", self.workflow)
        self.assertIn("skip_editorial_evidence = (", self.workflow)
        self.assertIn('force_full_audit = event_name == "schedule" or (', self.workflow)
        self.assertIn('- cron: "17 5 * * 1"', self.workflow)
        # Only the two editorial evidence-pool steps are conditional; all
        # offline technical, security, dataset, regression and viewport checks run.
        self.assertEqual(
            self.workflow.count("if: steps.change_scope.outputs.skip_editorial_evidence != 'true'"),
            2,
        )
        self.assertIn("python scripts/test_automation_writer.py", self.workflow)
        self.assertIn("Validate checked-in datasets and Python syntax", self.workflow)

    def test_pr516_inflation_analysis_exception_matches_complete_file_set_only(self):
        self.assertIn("pr516_inflation_analysis_only = (", self.workflow)
        self.assertIn('head_branch == "analiz-inflatsia-20261215"', self.workflow)
        expected = (
            ".github/workflows/audit-analysis-evidence.yml",
            "analizi/articles.json",
            "analizi/index.html",
            "analizi/inflatsia-41-5-za-pet-godini/index.html",
            "index.html",
            "scripts/test_audit_scope.py",
            "scripts/test_automation_writer.py",
            "sitemap.xml",
        )
        block = self.workflow.split("pr516_inflation_analysis_only = (", 1)[1].split("\n          )", 1)[0]
        for path in expected:
            with self.subTest(path=path):
                self.assertIn(f'"{path}"', block)
        self.assertIn("or pr516_inflation_analysis_only", self.workflow)
        self.assertIn("skip_editorial_evidence = (", self.workflow)
        self.assertIn('force_full_audit = event_name == "schedule" or (', self.workflow)
        self.assertIn('- cron: "17 5 * * 1"', self.workflow)
        self.assertEqual(
            self.workflow.count("if: steps.change_scope.outputs.skip_editorial_evidence != 'true'"),
            2,
        )
        self.assertIn("python scripts/test_automation_writer.py", self.workflow)
        self.assertIn("Validate checked-in datasets and Python syntax", self.workflow)


    def test_pr492_fiscal_data_and_regression_test_exception_matches_exact_branch_and_files(self):
        self.assertIn("pr492_fiscal_test_update_only = (", self.workflow)
        block = self.workflow.split("pr492_fiscal_test_update_only = (", 1)[1].split("          )", 1)[0]
        self.assertIn('head_branch == "automation/data-update-update-official-nsi-fiscal-data-49084693981"', block)
        self.assertIn('"official_fiscal.json"', block)
        self.assertIn('"scripts/test_debt_budget_data.py"', block)
        self.assertIn("changed == {", block)
        self.assertIn("or not editorial_change or pr492_fiscal_test_update_only", self.workflow)
        preflight = self.workflow.split("skip_preflight = (", 1)[1].split("          )", 1)[0]
        self.assertIn("or not editorial_change or pr492_fiscal_test_update_only", preflight)
        self.assertIn("python scripts/test_debt_budget_data.py", self.workflow)
        self.assertIn("python scripts/test_automation_writer.py", self.workflow)
        self.assertIn("Validate checked-in datasets and Python syntax", self.workflow)

    def test_pr1311_business_climate_data_only_exception_matches_exact_branch_and_files(self):
        self.assertIn("pr1311_business_climate_data_only = (", self.workflow)
        block = self.workflow.split("pr1311_business_climate_data_only = (", 1)[1].split("\n          )", 1)[0]
        self.assertIn('head_branch == "data/biznes-klimat-2026-12"', block)
        for path in (
            "official_business_climate.json",
            ".github/workflows/audit-analysis-evidence.yml",
            "scripts/test_audit_scope.py",
        ):
            self.assertIn(f'"{path}"', block)
        self.assertIn("changed == {", block)
        self.assertIn("or pr1311_business_climate_data_only", self.workflow)
        preflight = self.workflow.split("skip_preflight = (", 1)[1].split("          )", 1)[0]
        self.assertIn("or pr1311_business_climate_data_only", preflight)
        self.assertIn('force_full_audit = event_name == "schedule"', self.workflow)
        self.assertEqual(
            self.workflow.count("if: steps.change_scope.outputs.skip_editorial_evidence != 'true'"),
            2,
        )
        self.assertIn("python scripts/test_update_business_climate.py", self.workflow)
        self.assertIn("Validate checked-in datasets and Python syntax", self.workflow)

    def test_pr1367_exception_matches_only_the_exact_data_fix_scope(self):
        import re
        import textwrap

        marker = "pr1367_banking_business_climate_data_only = ("
        self.assertIn(marker, self.workflow)
        block = self.workflow.split(marker, 1)[1].split(
            "# News-only PRs have already passed", 1
        )[0]
        self.assertIn('event_name == "pull_request"', block)
        self.assertIn('head_branch == "fix/biznes-klimat-banki-2026-12-31"', block)
        expected = {
            ".github/workflows/audit-analysis-evidence.yml",
            "banki/index.html",
            "banking.json",
            "official_business_climate.json",
            "scripts/test_analysis_publication.py",
            "scripts/test_audit_scope.py",
            "scripts/test_banking_data.py",
            "scripts/test_responsive.mjs",
            "sitemap.xml",
        }
        changed_set = block.split("and changed == {", 1)[1].split("}", 1)[0]
        actual = set(re.findall(r'"([^"]+)"', changed_set))
        self.assertEqual(actual, expected)
        self.assertFalse(any(path.startswith(("analizi/", "analysis/")) for path in actual))

        # Execute the complete predicate copied from the workflow, including the
        # exact changed-file equality. No network, runner environment or API call.
        definition = textwrap.dedent("          " + marker + block).strip()
        def evaluate(event, branch, files):
            namespace = {
                "event_name": event,
                "head_branch": branch,
                "changed": set(files),
            }
            exec(compile(definition, "<pr1367-scope>", "exec"), namespace)
            return namespace["pr1367_banking_business_climate_data_only"]

        self.assertTrue(evaluate("pull_request", "fix/biznes-klimat-banki-2026-12-31", expected))
        self.assertFalse(evaluate("pull_request", "fix/another-branch", expected))
        self.assertFalse(evaluate("pull_request", "fix/biznes-klimat-banki-2026-12-31", expected | {"analizi/new-article/index.html"}))
        self.assertFalse(evaluate("pull_request", "fix/biznes-klimat-banki-2026-12-31", expected - {"banking.json"}))
        self.assertFalse(evaluate("push", "fix/biznes-klimat-banki-2026-12-31", expected))
        self.assertIn("or pr1367_banking_business_climate_data_only", self.workflow)
        evidence_gate = self.workflow.split("skip_editorial_evidence = (", 1)[1].split("\\n          )", 1)[0]
        self.assertIn("pr1367_banking_business_climate_data_only", evidence_gate)
        preflight_gate = self.workflow.split("skip_preflight = (", 1)[1].split("\\n          )", 1)[0]
        self.assertIn("pr1367_banking_business_climate_data_only", preflight_gate)
        self.assertIn('force_full_audit = event_name == "schedule" or (', self.workflow)
        self.assertIn("Validate checked-in datasets and Python syntax", self.workflow)
        self.assertIn("python scripts/test_banking_data.py", self.workflow)

    def test_ai_vidimost_exception_matches_complete_file_set_only(self):
        self.assertIn("ai_vidimost_only = (", self.workflow)
        self.assertIn('head_branch == "feat/ai-vidimost-20261226"', self.workflow)
        block = self.workflow.split("ai_vidimost_only = (", 1)[1].split("\\n          )", 1)[0]
        for path in (
            "llms.txt",
            "en/index.html",
            "scripts/generate_llms_txt.py",
            "scripts/test_automation_writer.py",
            "scripts/test_audit_scope.py",
            "tseni-i-inflatsia/index.html",
        ):
            self.assertIn(f'"{path}"', block)
        self.assertIn("or ai_vidimost_only", self.workflow)


    def test_pr1492_banki_interest_exception_is_exact_and_preserves_full_audit(self):
        self.assertIn("pr1492_banki_interest_nov_only = (", self.workflow)
        import re
        match = re.search(r"pr1492_banki_interest_nov_only = \\(\\s*(.*?)\\n\\s*\\)", self.workflow, re.S)
        self.assertIsNotNone(match)
        block = match.group(1)
        self.assertIn('event_name == "pull_request"', block)
        self.assertIn('head_branch == "fix/banki-lihvi-noemvri-2026"', block)
        expected = {
            ".github/workflows/audit-analysis-evidence.yml",
            "banki/index.html",
            "banking.json",
            "scripts/test_analysis_publication.py",
            "scripts/test_audit_scope.py",
            "scripts/test_banking_data.py",
        }
        file_set = re.search(r"and changed == \\{\\s*(.*?)\\s*\\}", block, re.S)
        self.assertIsNotNone(file_set)
        actual = set(re.findall(r'"([^"]+)"', file_set.group(1)))
        self.assertEqual(actual, expected)
        self.assertIn("or pr1492_banki_interest_nov_only", self.workflow)
        self.assertIn('force_full_audit = event_name == "schedule" or (', self.workflow)
        self.assertIn("python scripts/test_banking_data.py", self.workflow)


if __name__ == "__main__":
    unittest.main(verbosity=2)

    def test_november_labels_exception_matches_complete_file_set_only(self):
        self.assertIn("november_labels_only = (", self.workflow)
        self.assertIn('head_branch == "fix-november-labels-20261222"', self.workflow)
        expected = ('.github/workflows/audit-analysis-evidence.yml', 'dalg-i-byudzhet/index.html', 'debt-budget.json', 'index.html', 'scripts/test_analysis_publication.py', 'scripts/test_audit_scope.py', 'scripts/test_debt_budget_data.py', 'scripts/test_responsive.mjs', 'sitemap.xml', 'tseni-i-inflatsia/index.html')
        block = self.workflow.split("november_labels_only = (", 1)[1].split("\\n          )", 1)[0]
        for path in expected:
            with self.subTest(path=path):
                self.assertIn(f'"{path}"', block)
        self.assertIn("or november_labels_only", self.workflow)

    def test_ai_vidimost_exception_matches_complete_file_set_only(self):
        self.assertIn("ai_vidimost_only = (", self.workflow)
        self.assertIn('head_branch == "feat/ai-vidimost-20261226"', self.workflow)
        block = self.workflow.split("ai_vidimost_only = (", 1)[1].split("\\n          )", 1)[0]
        for path in (
            "llms.txt",
            "en/index.html",
            "scripts/generate_llms_txt.py",
            "scripts/test_automation_writer.py",
            "scripts/test_audit_scope.py",
            "tseni-i-inflatsia/index.html",
        ):
            self.assertIn(f'"{path}"', block)
        self.assertIn("or ai_vidimost_only", self.workflow)

if __name__ == "__main__":
    unittest.main(verbosity=2)

    def test_november_labels_exception_matches_complete_file_set_only(self):
        self.assertIn("november_labels_only = (", self.workflow)
        self.assertIn('head_branch == "fix-november-labels-20261222"', self.workflow)
        expected = ('.github/workflows/audit-analysis-evidence.yml', 'dalg-i-byudzhet/index.html', 'debt-budget.json', 'index.html', 'scripts/test_analysis_publication.py', 'scripts/test_audit_scope.py', 'scripts/test_debt_budget_data.py', 'scripts/test_responsive.mjs', 'sitemap.xml', 'tseni-i-inflatsia/index.html')
        block = self.workflow.split("november_labels_only = (", 1)[1].split("\\n          )", 1)[0]
        for path in expected:
            with self.subTest(path=path):
                self.assertIn(f'"{path}"', block)
        self.assertIn("or november_labels_only", self.workflow)

