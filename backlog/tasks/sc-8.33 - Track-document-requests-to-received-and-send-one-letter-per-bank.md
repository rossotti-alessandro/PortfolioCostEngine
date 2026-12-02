---
id: SC-8.33
title: Track document requests to received and send one letter per bank
status: To Do
assignee: []
owner: ""
model: ""
progress: 0
branch: ""
pr: ""
created_date: "2026-12-02 21:05"
updated_date: "2026-12-02 21:05"
labels:
  - ui
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - "backend/src/pce/requests_letter.py"
  - "backend/tests/test_requests_letter.py"
  - "frontend/src/pages/Costs.tsx"
spec_ref: docs/design/SYSTEM_DESIGN.md
rule_refs:
  - ".claude/rules/privacy.md"
---

> **One-liner**: Missing documents are the main thing between a first look and a verified cost; mark a request received when the matching document is uploaded, and produce one FinSA request letter per bank as a PDF.

## Description

### Context

Requests are listed with a manual status and one "Copy request letter" text for all banks (FR-11 partial). Nobody
sees how long a request has been open, and a new upload does not close the request it answers.

### User Flow Impact

Each request shows "asked on", days open and closes itself when a document of the requested type for that bank or
ISIN arrives. One letter PDF per bank (EN/IT/DE), citing FinSA art. 26 / MiFID ex-post report.

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. Match uploaded document type + institution (or ISIN for KIDs) to open request keys; log the auto-close in the audit trail.
2. Letter per bank from the existing letter text; reportlab like report.py; no client data beyond name and account reference the analyst types.
3. Scorecard actions (SC-7.25) drop closed requests automatically.

### Risks & Follow-ups

A wrong auto-match would hide a real gap: auto-close only on exact type + institution, otherwise suggest.

## Acceptance Criteria

- [ ] #1 Uploading the requested KID closes the KID request for that ISIN and only that one
- [ ] #2 A document from another bank never closes a request (test)

## Implementation Notes

## Outcome

## Issues Encountered
