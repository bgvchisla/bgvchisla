#!/usr/bin/env python3
"""Regression tests for editorial evidence gating of isolated frontend changes."""
from pathlib import Path
import re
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
        assignment = re.search(
            r"^\s*skip_editorial_evidence\s*=\s*(.+)$",
            self.workflow,
            re.MULTILINE,
        )
        self.assertIsNotNone(assignment)
        self.assertIn("accessibility_contrast_only", assignment.group(1))
        self.assertIn("audit_workflow_only", assignment.group(1))
        self.assertIn("github.head_ref == 'fix/masthead-note-ci-scope-20261206'", self.workflow)
        self.assertIn("github.head_ref == 'fix/masthead-note-contrast-current-main-20261206'", self.workflow)
        self.assertIn("github.head_ref == 'fix/accessibility-contrast-editorial-scope-20261206'", self.workflow)
        self.assertIn("github.ref_name == 'fix/accessibility-contrast-editorial-scope-20261206'", self.workflow)
        self.assertIn("|fix/accessibility-contrast-editorial-scope-20261206|fix/ad-tagline-contrast-20261204|fix/masthead-note-ci-scope-20261206|fix/masthead-note-contrast-current-main-20261206) ;;", self.workflow)
        self.assertIn("github.head_ref == 'fix/ad-tagline-contrast-20261204'", self.workflow)
        self.assertIn("github.ref_name == 'fix/ad-tagline-contrast-20261204'", self.workflow)

    def test_masthead_note_selector_removal_is_classified_as_accessibility_css_only(self):
        self.assertIn('masthead_note_contrast_only = False', self.workflow)
        self.assertIn('change_lines == ["-.masthead-note,"]', self.workflow)
        self.assertIn('or masthead_note_contrast_only', self.workflow)
        self.assertIn('accessibility_contrast_only or masthead_note_contrast_only or audit_workflow_only', self.workflow)

    def test_both_evidence_lanes_use_the_same_gate(self):
        self.assertEqual(
            self.workflow.count(
                "if: steps.change_scope.outputs.skip_editorial_evidence != 'true'"
            ),
            2,
        )

    def test_workflow_policy_regression_pr_has_exact_two_file_scope(self):
        self.assertIn(
            '"scripts/test_audit_scope.py",',
            self.workflow,
        )
        self.assertIn(
            'and changed == {\n'
            '                  ".github/workflows/audit-analysis-evidence.yml",\n'
            '                  "scripts/test_audit_scope.py",',
            self.workflow,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
