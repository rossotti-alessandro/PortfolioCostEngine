---
id: SC-5.103
title: Lists with the purchases and sales under each security are read
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.103-accounts"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/354"
created_date: "2027-01-02 17:20"
updated_date: "2027-01-02 16:20"
labels:
  - extraction
dependencies: [SC-5.102]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/ledger.py
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_account_of_each_security.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: trust accounts print each security with its movements and a closing line; the closing line is the holding.

## Description

### Context
Two public trust files (41 and 29 holdings) print a block for each security: opening holding, purchases, sales, and a last row of
figures alone. The app read none of the first and 8 of the second, and proposed rows of the table of sales.

### User Flow Impact
- Such a list is read from its closing lines. Securities sold completely are left out.
- It counts when the quantities of every block add up and the values add up to a figure the document prints; otherwise it waits.

### Performance / Efficiency Impact
None measurable. No new dependency.

### Proposed Approach
- `ledger.read`, used by the titled reader when proven and by the proposals when not

### Risks & Follow-ups
- only for documents with three blocks or more that have a sale: without one, a sub-total looks the same
- open: Italian yearly accounts with "rimanenza" and "Totale" rows (h35 cento)

## Acceptance Criteria

- [x] #1 the closing line gives quantity and value, the block its name
- [x] #2 securities sold completely are no holdings
- [x] #3 counted only when the list adds up to a printed figure
- [x] #4 a list with sub-totals is not taken for such an account

## Outcome

| Document (already known, no accuracy claim) | Before | After |
|---|---|---|
| Scottish trust, scanned | 0 of 41 | 41 of 41, adds up to the printed 311,866.98 |
| English trust | 8 of 29, waiting, 8 wrong | 29 of 29, adds up to the printed 1,329,472 |

No other of the 104 labelled documents and about 130 other public files takes this path (scanned pages without text not checked there).

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.103-accounts | d68f7363 | 2027-01-02 | account reader, tests |
