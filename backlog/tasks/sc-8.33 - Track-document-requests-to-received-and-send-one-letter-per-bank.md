---
id: SC-8.33
title: Track document requests to received and send one letter per bank
status: "Done"
assignee: []
owner: "Define client cost score and key features"
model: "claude-opus-5-5"
progress: 100
branch: "claude/project-thread-x9vvsh"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/101"
created_date: "2026-12-02 21:05"
updated_date: "2026-12-02 21:29"
labels:
  - ui
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - "backend/src/pce/doc_requests.py"
  - "backend/tests/test_doc_requests.py"
  - "backend/src/pce/api.py"
  - "backend/tests/test_api.py"
  - "frontend/src/pages/Costs.tsx"
  - "frontend/src/lib/api.ts"
  - "frontend/src/lib/types.ts"
  - "frontend/src/lib/it.ts"
  - "frontend/tests/e2e/requests.spec.ts"
  - "docs/app/FEATURE_MAP.md"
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
ISIN arrives. One letter PDF per bank (EN/IT/DE), written as the account holder's request (no legal article cited until counsel confirms one).

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. Requests are recomputed from the evidence, so a document that fills the gap already removes its request. New:
   a matching document that arrived but did not fill the gap is shown as "received, still open: check it"
   (type + institution, or ISIN for KIDs and termsheets).
2. Downloading a bank's letter PDF marks its requests sent; the list shows "sent on" and days open.
3. Letter per bank, EN/IT, from the request texts as the analyst sees them; reportlab like report.py; account
   number left as a blank for the client to fill. Audit logs institution and count, never the text.
4. Scorecard actions (SC-7.25) already drop closed requests.

### Risks & Follow-ups

A wrong auto-match would hide a real gap: auto-close only on exact type + institution, otherwise suggest.

## Acceptance Criteria

- [x] #1 A received KID marks only the request for its own ISIN
- [x] #2 A document from another bank never marks a request (test)
- [x] #3 Downloading a bank's letter marks only that bank's requests as sent, with the date

## Implementation Notes

- Requests already vanish when a document fills the gap (recomputed). Added: `doc_requests.received()` (type +
  bank via `inst_key`, ISIN for KIDs/termsheets), `sent_at` from `RequestState.updated_at` (PATCH now refreshes
  it), `POST /requests/letter.pdf` (items as the analyst sees them, marks the keys sent, audit logs bank + count).
- No schema change. No legal article in the letter until counsel confirms one.
- Synthetic P-1042: the Barrier Reverse Convertible termsheet is shown as "received, gap still open" (it does not
  state the issuer margin): exactly the case the analyst could not see before.

## Outcome

- **Status**: completed

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-x9vvsh | eea4b46 | 2026-12-02 | Received documents, sent date, letter PDF endpoint, tests |
| claude/project-thread-x9vvsh | c5e54ed | 2026-12-02 | Letter per bank, sent date and received-but-open on Costs, e2e |

## Issues Encountered
