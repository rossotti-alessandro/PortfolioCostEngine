---
id: SC-5.56
title: Read PDFs with a broken link note
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.56-broken-link-notes"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/191"
created_date: "2026-12-24 04:20"
updated_date: "2026-12-24 03:40"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P0
paths_owned:
  - backend/src/pce/extraction/layout.py
  - backend/tests/test_form_fields.py
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a PDF whose link note holds broken text is read instead of failing the upload.

## Description

### Context
Two public price lists (HSBC Private Bank Luxembourg, VKB-Bank) failed on upload with a `UnicodeDecodeError`: pdfplumber
could not decode the text of a link note, which the app never uses. Found by the thread "Expand real-document tests and
benchmarks"; the one-page benchmark cuts do not show it.

### User Flow Impact
Such documents now open.

### Performance / Efficiency Impact
None.

### Proposed Approach
Open the PDF with pdfplumber's `raise_unicode_errors=False`: a note that cannot be decoded is skipped with a warning.

### Risks & Follow-ups
None known: note text is not used by any reader. Form field values are decoded by our own code, unchanged.

## Acceptance Criteria

- [x] #1 both documents read in full (26 and 3 pages)
- [x] #2 a synthetic PDF with a broken note fails before the change and passes after

## Implementation Notes

Based on main 98c050e.

## Outcome

- **Status**: completed

Both documents failed before and read in full after.

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.56-broken-link-notes | b2cb801 | 2026-12-24 | skip notes that cannot be decoded |
