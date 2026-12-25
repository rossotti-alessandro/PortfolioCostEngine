---
id: SC-8.59
title: Scan pages straightened and checked on the phone
status: "Done"
assignee: []
owner: "Perfect phone scan to final report"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-8eaxm0"
pr: ""
created_date: "2026-12-25 00:50"
updated_date: "2026-12-25 01:03"
labels:
  - "frontend"
  - "backend"
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - "backend/src/pce/scan_upload.py"
  - "backend/src/pce/extraction/photo.py"
  - "frontend/src/components/ScanDialog.tsx"
  - "frontend/src/components/ScanPage.tsx"
  - "frontend/src/lib/photos.ts"
spec_ref: docs/adr/0004-privacy-local-first.md
rule_refs:
  - ".claude/rules/extraction.md"
  - ".claude/rules/frontend.md"
---

> **One-liner**: While the person still holds the paper, the phone shows each page as it will be saved and says when it cannot be read.

## Description

### Context

Photos were straightened only after the upload, out of sight. A blurred, dark or cut page came back later as missing or wrong figures. A bright object on the table bent the page, and a failed save lost the photos.

### User Flow Impact

Each photo is straightened and checked at once. A bad page is marked with the reason. The person can retake it, move the four edges, turn it or keep it. Closing the dialog or a failed save keeps the pages.

### Performance / Efficiency Impact

About 3 to 4 s per page on 4 CPUs, while the next page is photographed. The save no longer cleans the pages again and the document is read in the background.

### Proposed Approach

1. `photo.check_photo`: edges from the largest four-sided region, problems from the reader's own scores.
2. `POST /api/scan/page`: returns the cleaned page, stores nothing, own request budget.
3. `ScanDialog` and `ScanPage`: marks, retake, edges, turn; `cleaned` upload keeps the pages as shown.

### Risks & Follow-ups

Thresholds come from SYNTHETIC photos; check them on real paper in the pilot. Glare over a figure is not detected. Without RapidOCR (low memory) only a cut page is reported.

## Acceptance Criteria

- [x] #1 A blurred, dark, far or cut SYNTHETIC page is marked; a clear one is not.
- [x] #2 A bright object beside the page does not move its edges.
- [x] #3 Retake, edges, turn, order, failed save and closing keep the right pages (e2e at 390 px).
- [x] #4 A page saved is the page shown, and screenshots keep their shape (SC-16.7).

## Implementation Notes

Word recall by full-page reader score, 3 SYNTHETIC pages: score 0.985 or more read 92 to 100% of words; below 0.975, 85% or fewer.

## Outcome

- **Status**: completed

## Issues Encountered

| Issue | Severity | Root Cause | Resolution | Prevention |
| ----- | -------- | ---------- | ---------- | ---------- |
| A strong shadow made the first version keep half a page | High | The shadow split the sheet into two bright parts | Large parts are joined first | `test_a_shadow_across_the_page_does_not_halve_it`; photo benchmark before every merge that touches `photo.py` |

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-8eaxm0 | 45d0d236 | 2026-12-25 | Page check, edges, retake, tests |
| claude/project-thread-8eaxm0 | 821f3a8f | 2026-12-25 | Shadow across the page |
