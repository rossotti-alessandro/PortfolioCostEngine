---
id: SC-8.45
title: Richer client report the firm and the analyst can configure
status: "In Progress"
assignee: []
owner: "Improve client reports and their settings"
model: "claude-opus-5-6"
progress: 5
branch: "claude/project-thread-4c4g1i"
pr: ""
created_date: "2026-12-24 20:55"
updated_date: "2026-12-24 20:52"
labels:
  - report
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - backend/src/pce/report.py
  - backend/src/pce/report_options.py
  - backend/src/pce/migrations/versions/0004_report_config.py
  - backend/tests/test_report_options.py
  - frontend/src/pages/Report.tsx
  - frontend/src/components/ReportOptions.tsx
  - frontend/src/pages/settings/ReportSection.tsx
spec_ref: docs/app/REPORT_OPTIONS.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/privacy.md", ".claude/rules/frontend.md"]
---

> **One-liner**: The client PDF shows cost per bank, per fund and per hidden cost, and the firm chooses its sections, wording and branding.

## Description

### Context
The PDF had one fixed layout: no chart, no cost per bank or product, hidden costs in one sentence, no logo or contact.

### User Flow Impact
The Report page gains the list of sections, a note to the client and a preview of the real PDF. Firm defaults and branding live in Settings.

### Performance / Efficiency Impact
No measurable impact: the PDF reads figures the engine already computed.

### Proposed Approach
1. `report_options.py`: options model, bank and product rows, per-review storage (`report_config`).
2. `report.py`: new sections, each behind an option.
3. `Report.tsx`: options card and PDF preview.

### Risks & Follow-ups
Options must never hide an unknown cost, the draft state or the synthetic mark. No new cost formula.

## Acceptance Criteria

- [ ] #1 Each option adds or removes exactly its section, in English and Italian
- [ ] #2 Unknown costs, draft state, SYNTHETIC mark and data basis print with every option off
- [ ] #3 Changing the sections or the note after approval invalidates the approval; totals never change
- [ ] #4 Every bank and product row reads the engine's figures; an unknown cost never prints as CHF 0

## Implementation Notes

## Outcome

- **Status**: partial

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
