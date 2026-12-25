---
id: SC-5.76
title: The second reader sees figures typed into a PDF form
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.76-form-second-reader"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/280"
created_date: "2026-12-25 00:20"
updated_date: "2026-12-25 00:07"
labels:
  - extraction
dependencies: [SC-5.42]
parent_task_id: SC-5
priority: P2
paths_owned:
  - backend/src/pce/extraction/verify.py
  - backend/tests/test_form_fields.py
spec_ref: docs/research/GOLD_SET.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a figure typed into a PDF form is confirmed by the second reader, not sent to a person for nothing.

## Description

### Context
The second reader compares every figure with the picture of the page. The picture was drawn without form values, so on a
fillable cost sheet it saw empty boxes and 106 right-reading figures of one public V-Bank sheet went to review.

### User Flow Impact
Fewer needless checks on fillable cost sheets.

### Performance / Efficiency Impact
None.

### Proposed Approach
Open the PDF with `layout.open_pdfium`, which draws the form, as the other readers do since SC-5.42.

### Risks & Follow-ups
Only PDFs with filled form fields change.

## Acceptance Criteria

- [x] #1 the second reader reads a value typed into a form
- [x] #2 a test fails without the change

## Implementation Notes

None.

## Outcome

- **Status**: completed

The public V-Bank sheet as uploaded: 9 -> 115 figures confirmed by both readers, 129 figures read before and after.

## Issues Encountered

The label page for this sheet was drawn without the form too, so its table is missing from the h18 gold (reported to the
benchmark thread).

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.76-form-second-reader | afe9616 | 2026-12-25 | second reader draws the form, test |
