---
id: SC-8.6
title: Client report and PDF export
status: "Done"
assignee: []
owner: ""
model: ""
progress: 100
branch: ""
pr: ""
created_date: "2026-11-06 15:05"
updated_date: "2026-12-03 10:29"
labels:
  - ui
  - report
dependencies:
  - SC-8.4
  - SC-8.5
  - SC-7.5
parent_task_id: SC-8
priority: P0
paths_owned:
  - "frontend/src/routes/report/**"
  - "backend/src/pce/report/**"
spec_ref: docs/research/UX_RECOMMENDATIONS.md
rule_refs:
  - ".claude/rules/frontend.md"
  - ".claude/rules/privacy.md"
---

> **One-liner**: Give the prospect a clear, honest one-page summary with an evidence appendix.

## Description

### Context

No report.

### User Flow Impact

Download a PDF with approved figures, assumptions, caveats, and a DEMO watermark when synthetic.

### Performance / Efficiency Impact

Export < 5 s.

### Proposed Approach

1. Report layout separate from analyst shell
2. Server-side PDF render
3. Only approved figures

### Risks & Follow-ups

See `docs/research/UX_RECOMMENDATIONS.md` and the rules listed in `rule_refs`.

## Acceptance Criteria

- [x] #1 Report contains no internal margin (test on payload and PDF text)
- [x] #2 Synthetic dataset always prints the SYNTHETIC DEMO watermark

## Implementation Notes

Reconciled in SC-1.5 (2026-12-03). Evidence on main, by criterion:
- #1: `tests/test_api.py::test_client_report_pdf_has_no_margin_and_marks_synthetic_data` (added in SC-1.5)
- #2: Same test: every page carries the synthetic mark; `report.py` draws the SYNTHETIC DEMO watermark

## Outcome

- **Status**: completed (reconciled in SC-1.5, 2026-12-03: the work was already on main)

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| main | 004cddb | 2026-11-13 | Demo app (PR #5) squashed onto main: the code this story asked for |
| claude/project-thread-x9vvsh | d1cb4b6 | 2026-12-03 | Missing test evidence added during SC-1.5 |
