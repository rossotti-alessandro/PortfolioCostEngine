---
id: SC-5.42
title: Read values printed in PDF form fields
status: "To Do"
assignee: []
owner: ""
model: ""
progress: 0
branch: ""
pr: ""
created_date: "2026-12-17 13:10"
updated_date: "2026-12-17 13:10"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/layout.py
  - backend/tests/unit/test_layout_forms.py
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: Some reports fill their figures into PDF form fields (AcroForm widgets); read those values
> as page text with their boxes, and render pages with forms drawn.

## Description

### Context
SC-17.20 found that the Moneyfarm ex-post cost report (held-out gold page g-cr-moneyfarm-image-p1) prints all 24
cost figures in filled form fields. pdfplumber text, pypdfium2 renders without `init_forms()` and
`corpus._one_page` (page import drops the AcroForm) all lose them, so the app reads an empty table. A PDF viewer
shows the figures. 1 of 77 gold pages; generated client reports may use forms more often.

### Proposed Approach
1. In the text reader, add widget annotations with a value (`/FT /Tx`, `/V`) as cells at their `/Rect`.
2. Render with `init_forms()` + `may_draw_forms=True` wherever a page image is made (OCR, VLM, evidence crops).
3. Keep the one-page copy's form fields (or flatten them) in `factory.corpus._one_page`.

## Acceptance Criteria

- [ ] #1 A SYNTHETIC PDF with filled form fields yields its values as cells with boxes (unit test).
- [ ] #2 Held-out gold Moneyfarm page: app finds its figures; no other gold or ocrbench page worse.

## Implementation Notes

## Outcome

## Branch & Commits
