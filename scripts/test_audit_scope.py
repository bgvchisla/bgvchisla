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

    def test_workflow_policy_regression_pr_has_exact_two_file_scope(self):
        self.assertIn('"scripts/test_audit_scope.py",', self.workflow)
        self.assertIn('and changed == {\n                  ".github/workflows/audit-analysis-evidence.yml",\n                  "scripts/test_audit_scope.py",', self.workflow)

if __name__ == "__main__":
    unittest.main(verbosity=2)
