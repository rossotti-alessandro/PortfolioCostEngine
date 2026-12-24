---
id: SC-5.65
title: Highlight the right place on a cropped PDF page
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.65-cropped-pages"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/212"
created_date: "2026-12-24 18:30"
updated_date: "2026-12-24 18:15"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P2
paths_owned:
  - backend/src/pce/extraction/layout.py
  - backend/src/pce/extraction/ruled.py
  - backend/src/pce/extraction/grid.py
  - backend/src/pce/extraction/linker.py
  - backend/src/pce/evaluation/provenance.py
  - backend/src/pce/evaluation/factory/steps.py
  - backend/tests/test_layout_cropped_page.py
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: on a PDF whose shown page is smaller than its paper size, the highlight lies on the figure again.

## Description

### Context
A PDF page has a paper size (media box) and may show only a part of it (crop box). The text reader counted from the
corner of the paper, the page picture from the corner of the shown part. On such a page every highlight sat beside its
figure, by 28 and 61 points on the sample that showed it, and the steps that look at the picture (second OCR reading,
table model) looked at the wrong place.

### User Flow Impact
The analyst who clicks a figure sees it highlighted, also on cropped pages. Text outside the shown page is not read.

### Performance / Efficiency Impact
None.

### Proposed Approach
One function opens a PDF for reading, `layout.open_plumber`, and sets the page origin to the corner of the shown page.
All extraction readers and the evidence check use it.

### Risks & Follow-ups
Rare: none of 572 public sample files has a cropped page among its first six. Documents read before this fix keep their
old boxes until they are read again. A filled form field on a page that is both cropped and rotated is not corrected.

## Acceptance Criteria

- [x] #1 the box of a figure lies on the printed figure with a crop box, a shifted paper origin and 90 or 270 degrees
- [x] #2 text outside the shown page is not read
- [x] #3 pages without a crop box read as before

## Implementation Notes

None.

## Outcome

- **Status**: completed

Highlights and page picture share one origin.

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.65-cropped-pages | cc3df87 | 2026-12-24 | one origin for text and picture |
