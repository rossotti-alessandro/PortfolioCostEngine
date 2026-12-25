---
id: SC-5.75
title: A fund's yearly report is not a price list and not a client statement
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.75-fund-reports"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/279"
created_date: "2026-12-24 23:55"
updated_date: "2026-12-25 00:02"
labels:
  - extraction
dependencies: [SC-5.74]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_real_documents.py
  - frontend/src/lib/it.ts
spec_ref: docs/research/GOLD_SET.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: what a fund holds is never shown as what the client holds.

## Description

### Context
Uploaded whole, two of five fund yearly reports of h20 were taken for a bank price list and others for the client's own
statement, so the fund's holdings would enter the client's portfolio value.

### User Flow Impact
A fund report has no document type and a warning says to use the KID for costs and the bank statement for holdings,
in English and Italian. The analyst can still set the type by hand.

### Performance / Efficiency Impact
None.

### Proposed Approach
A document is a fund report when a title on its first three pages names a yearly or half-yearly report and it prints two or
more terms of fund accounts ("Sondervermögen", "actif net", "società di gestione"). A bank's yearly report to a client
prints none. A KID stays a KID.

### Risks & Follow-ups
- The fund parts of the holdings benchmark, read as whole documents, now give no holdings unless the type is set by hand.
- A report without a title that names it (ANU student fund) is not recognised.

## Acceptance Criteria

- [x] #1 fund reports of h19 and h20 are recognised, no other of the 326 sample documents is
- [x] #2 holdings found page by page do not change
- [x] #3 no fee figure is lost on the 502 practice pages

## Implementation Notes

None.

## Outcome

- **Status**: completed

11 of the 12 fund reports recognised, 0 of 314 other documents. These documents were used to write the rule, so this is not
a fresh number. Holdings page by page and fees on the 502 practice pages (14,410) unchanged.

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.75-fund-reports | 903e7a7 | 2026-12-25 | recognise fund reports, warning in EN and IT, tests |
