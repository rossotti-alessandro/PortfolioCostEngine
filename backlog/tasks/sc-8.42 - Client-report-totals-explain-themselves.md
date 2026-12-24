---
id: SC-8.42
title: Client report totals explain themselves
status: "Done"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-8.42-client-report-totals"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/213"
created_date: "2026-12-24 17:30"
updated_date: "2026-12-24 20:44"
labels:
  - ux
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - backend/src/pce/report.py
  - backend/tests/test_report_totals.py
  - frontend/src/pages/Report.tsx
  - backend/tests/test_report_pdf_qa.py
  - frontend/src/lib/it.ts
spec_ref: docs/research/QA_JUDGE.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/testing.md"]
---

> **One-liner**: every total in the client PDF and report screen adds up or says why not, and the Italian PDF has no English left.

## Description

### Context
QA judge run of 2026-12-24 on the SYNTHETIC two-bank pack. The PDF tiles show CHF 63'874 today and CHF 54'337 proposed, but a saving of CHF 8'417, not 9'537: stamp duty is in the first figure only. The footnote says a total 'includes' costs that it leaves out. The appendix lists nine-month fees scaled to a year as 'Observed' without saying so. The PDF counts 59 open points and the screen 57. Requests are both numbered 2. The Italian PDF holds English sentences and its footer runs off the page.

### Proposed Approach
Text and table changes in report.py only; no formula changes. The report screen leads with the same all-in total as the PDF and gets a total row.

## Acceptance Criteria

- [x] #1 The saving tile and the like-for-like line state the amount left out
- [x] #2 The footnote says unknown costs are left out
- [x] #3 Lines scaled to a year say so in the appendix, which sums to the headline
- [x] #4 Screen and PDF show the same headline total and the same count of open points
- [x] #5 No English sentence in the Italian PDF and no text outside the margins

## Implementation Notes

## Outcome

Screen and PDF lead with the same all-in total. The amount left out of the comparison is printed next to the saving. The appendix marks fees scaled to a year and sums to the headline. Unknown costs are counted once as documents to ask for. The Italian PDF is complete and stays inside the page. Texts and tables only: no formula changed.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-8.42-client-report-totals | dfcd82c | 2026-12-24 | see Outcome |
