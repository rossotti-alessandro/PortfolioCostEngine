---
id: SC-5.2
title: Scanned pages: OCR branch via OCRmyPDF subprocess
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
  - extraction
dependencies:
  - SC-5.1
parent_task_id: SC-5
priority: P0
paths_owned:
  - "backend/src/pce/extraction/ocr/**"
  - "backend/tests/integration/ocr/**"
spec_ref: docs/adr/0003-document-extraction-and-ocr.md
rule_refs:
  - ".claude/rules/extraction.md"
---

> **One-liner**: Read scanned or photographed statements with the same evidence guarantees as digital ones.

## Description

### Context

No OCR path.

### User Flow Impact

Scans work; low-confidence words are flagged for review.

### Performance / Efficiency Impact

OCR ~2-5 s per page; runs as a background job with progress.

### Proposed Approach

1. Detect pages without text layer
2. ocrmypdf CLI subprocess with eng+ita+deu+fra, --skip-text
3. Re-run 5.1 on the OCRed PDF; carry OCR confidence

### Risks & Follow-ups

See `docs/adr/0003-document-extraction-and-ocr.md` and the rules listed in `rule_refs`.

## Acceptance Criteria

- [x] #1 A rendered (image-only) synthetic page yields the same amounts as the digital one
- [x] #2 No process imports ocrmypdf (canary test still passes)

## Implementation Notes

Reconciled in SC-1.5 (2026-12-03). Evidence on main, by criterion:
- #1: `tests/test_pipeline.py::test_scanned_statement_read_by_ocr`, `tests/test_toolchain.py::test_scanned_page_ocr_recovers_amount_with_box`
- #2: `tests/test_toolchain.py::test_canary_ocrmypdf_import_patches_pdfminer_globally`; OCRmyPDF runs as a subprocess

## Outcome

- **Status**: completed (reconciled in SC-1.5, 2026-12-03: the work was already on main)

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| main | 004cddb | 2026-11-13 | Demo app (PR #5) squashed onto main: the code this story asked for |
