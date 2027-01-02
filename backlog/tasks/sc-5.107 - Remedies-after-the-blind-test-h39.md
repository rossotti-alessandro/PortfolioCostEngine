---
id: SC-5.107
title: Remedies after the blind test h39
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.107-h39"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/361"
created_date: "2027-01-02 22:00"
updated_date: "2027-01-02 20:56"
labels:
  - extraction
dependencies: [SC-5.106]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/layout.py
  - backend/src/pce/extraction/ledger.py
  - backend/src/pce/extraction/proposals.py
  - backend/src/pce/extraction/turned.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: the page's own arithmetic names the market value, signed forms no longer stop the reader, group totals and receivables are no holdings.

## Description

### Context
The blind test h39 (SC-9, PR 360) read 608 of 759 holdings, 95 wrong and not flagged, and one document not at all.

### User Flow Impact
- Totals change where a book value was taken for the market value, or a receivable or a group total was counted.

### Performance / Efficiency Impact
None measurable.

### Proposed Approach
- units times price proves which column is the market value, when the titles say too little
- amortised cost is a book value; "Market Val" is a market value
- a column of words titled "Shares" is no quantity; names come from the column that tells the rows apart
- receivables and payables, and "X Total Total Count 5", are no holdings
- pdfplumber gets only the filled form fields: references of a signature no longer lead it in a circle
- a scan whose text layer holds only blanks is turned like any other scan
- lists with an account of each security: a gain after the value, negative sale rows, and the printed sum

### Risks & Follow-ups
- h39 is known now: the next unseen set (h40) tells what carries over

## Acceptance Criteria

- [x] #1 each fault has a test on SYNTHETIC data
- [x] #2 no older document loses a security

## Outcome

Both sets are known documents: a regression check, not an accuracy claim.

| | Before | After |
|---|---|---|
| h39: counted right, of 759 | 608 | 724 |
| h39: counted wrong | 95 | 6 |
| h39: waiting right / wrong | 4 / 9 | 29 / 9 |
| 127 older documents: counted right | 5,831 | 5,828 |
| 127 older documents: counted wrong | 47 | 47 |
| 127 older documents: waiting right / wrong | 1,095 / 334 | 1,095 / 334 |

The three rows less are receivables (h26, h29). Those gold sets list them as holdings, h39 does not.

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.107-h39 | 52310755 | 2027-01-02 | rules and tests |
