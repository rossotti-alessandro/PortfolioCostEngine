---
id: SC-5.80
title: Read a holdings table with columns a person named, and remember them
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.80-confirmed-columns"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/298"
created_date: "2026-12-25 03:10"
updated_date: "2026-12-25 02:20"
labels:
  - extraction
dependencies: [SC-5.79]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/documents.py
  - backend/src/pce/extraction/layout.py
  - backend/src/pce/api.py
  - backend/src/pce/db.py
  - backend/src/pce/erasure.py
  - backend/src/pce/migrations/versions/0008_table_layout.py
  - backend/tests/test_confirmed_columns.py
spec_ref: docs/research/GOLD_SET.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/privacy.md"]
---

> **One-liner**: an analyst says once which column is which, and the app reads that table on this statement and the next ones.

## Description

### Context
On two new sets of public statements 147 holdings were missed. 79 of them print no price or do not multiply out, so
the page's figures cannot prove them and no better rule or model would.

### User Flow Impact
None yet: the screen is a story of its own. The server can list the columns of a page and take the named ones.

### Performance / Efficiency Impact
Listing the columns reads one page. Naming them reads the document again, like "read again" does today.

### Proposed Approach
`columns.py` finds the columns by the white space the rows share. The named columns are kept for the firm. They are
used again only on a document that prints the same titles in the same order, or on the next pages of the same one.

### Risks & Follow-ups
A row only the named columns explain goes to review with its own reason, so portfolio totals can change but nothing
passes unseen. The screen comes next.

## Acceptance Criteria

- [x] #1 a table without prices is read once its columns are named, and every such row waits for a person
- [x] #2 the next statement with the same titles is read without asking again, for the same firm only
- [x] #3 a table with other titles, or the same titles in another order, is left alone
- [x] #4 wrongly named columns can be forgotten, and the activity log says who named them
- [x] #5 a statement says which pages hold a table that was not read
- [x] #6 no figure of the client is stored with the layout, and it is deleted with its client or document

## Implementation Notes

New table `table_layout` (revision 0008): places, titles and meanings of the columns. A title can hold the name of the
account, so the layout is deleted with the client. Shared contracts touched: `db/`, one migration.

## Outcome

- **Status**: completed

Simulated on public pages already used for tuning, so not a fresh result and not a reading accuracy: a person helped.
The columns were named on the first page with holdings of each document. "Wrong" counts rows that match no gold row,
the ones the reader already gave included; every row the columns add goes to review.

| Pages | Holdings | Read before | Read with the columns | Wrong before | Wrong with them |
| ----- | -------- | ----------- | --------------------- | ------------ | --------------- |
| Newest set (h22), all | 101 | 23 | 95 | 1 | 2 |
| All sets, page the columns were named on | 723 | 613 | 668 | 26 | 45 |
| All sets, later pages of the same document | 121 | 56 | 104 | 2 | 6 |

Used on the pages of other documents (2,408 pairs), the columns matched 16 times: funds of one house and statements
with the same titles.

The mark "table not read" (`profile.unread_tables`) was tried on every page of 23 public statements (524 pages): 10
pages marked, 5 of them pages whose labels hold holdings the app missed, the other 5 not labelled. A 116-page
newsletter with model portfolios got 48 more.

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.80-confirmed-columns | b281b2c | 2026-12-25 | reader, two calls, storage, tests |
| claude/sc-5.80-confirmed-columns | 5a6ee56 | 2026-12-25 | unread tables, counts, forgetting |
