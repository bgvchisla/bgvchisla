# Editorial audit baseline

Known pre-existing editorial-evidence shortfall, recorded 2026-12-13:

- `python scripts/analysis_evidence.py --lane bulgaria` fails with
  insufficient editorial evidence (3 domestic materials, 0 international
  context materials, 2 publishers; the gate requires at least 2 domestic,
  1 international context, 4 selected and 2 publishers).
- This reflects the current news/evidence pool, not any single PR diff.

Policy:

- PRs that do not touch analyses, the evidence pool or root datasets are
  not blocked by this baseline failure; all technical, security, data,
  regression and viewport checks still run and must pass.
- PRs that do touch editorial paths, and the weekly scheduled full audit,
  still run the evidence audit and fail while the shortfall persists.
- Remove this entry once the scheduled full audit passes; do not lower
  the evidence thresholds to clear the baseline.
