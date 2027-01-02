---
id: SC-5.98
title: Likely holdings are proposed to the analyst instead of staying a gap
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.98-trusted-tables"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/345"
created_date: "2027-01-02 09:20"
updated_date: "2027-01-02 10:21"
labels:
  - extraction
dependencies: [SC-5.97]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/proposals.py
  - backend/src/pce/extraction/data/rows.pkl
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/evaluation/train_rows.py
  - backend/src/pce/analysis.py
  - backend/src/pce/api.py
  - backend/tests/test_proposed_holdings.py
  - frontend/src/components/TableColumns.tsx
  - frontend/src/lib/it.ts
  - frontend/src/lib/trail.ts
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: a table that prints no proof of its rows is shown "to check", in no total, instead of not at all.

## Description

### Context
Four blind sets in a row (h30 to h33) showed the same: each round of layout rules fixed the documents in hand and gained nothing on new
ones. On h33 the app found 307 of 435 holdings alone and 415 once a person confirmed the columns it had guessed itself. The guess was
there, but the app said nothing until somebody asked for it.

### User Flow Impact
- Rows that are probably holdings appear with their source, marked "to check". They are in no total until a person accepts them, or
  confirms the columns of their table with one click on the Documents page. A check says how many wait.
- Nothing is proposed when the holdings read already make the printed total, or when a table names mostly products read elsewhere.
- A document of unknown type with three or more such rows is taken for a statement.

### Performance / Efficiency Impact
Under 1% of the reading time. The model file has 387 kB and runs on the firm's computer.

### Proposed Approach
- `extraction/proposals.py`: one model scores the name of a row, a second one the row in its table
- `evaluation/train_rows.py`: trained on 670 labelled public pages (h24 to h33) and 51 tables of documents without holdings; each page
  is tested by models that never saw its issuer
- `analysis.awaits_person` keeps the proposed rows out of holdings, totals and reconciliation

### Risks & Follow-ups
- about three of ten proposed rows are wrong over all sets: purchases of the quarter, sectors, a second view of the same funds
- the model also doubts half of the wrong holdings the app counts today, and 2% of the right ones: marking those is the next step
- h33 is used now: the next claim is h34, read once by the benchmark thread

## Acceptance Criteria

- [x] #1 likely rows without proof are shown for a check, with page and place
- [x] #2 they are in no total until a person accepts them or confirms the columns
- [x] #3 account movements, price lists, fund sheets and KIDs give none
- [x] #4 the holdings counted today do not change

## Outcome

Whole documents, each read with models that never saw its issuer. The sets are used, so this is no accuracy claim.

| | Counted, as before | Proposed right | Proposed wrong |
|---|---|---|---|
| h33 (435) | 307 | 97 | 6 |
| h32 (521) | 450 | 43 | 39 |
| h31 (508) | 479 | 7 | 27 |
| h30 (861) | 765 | 0 | 24 |
| h26 (383) | 312 | 63 | 0 |
| h24, h25 (1,000) | 899 | 54 | 4 |
| closed documents (held_out, 81) | 66 | 8 | 3 |

About 190 public price lists, fund sheets, KIDs and terms: one fund sheet was taken for a statement before the model learned from such
documents, none of about 110 read after, nor that fund sheet.

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.98-trusted-tables | 34e450d0 | 2027-01-02 | models, reader, analysis, screen texts, tests |
