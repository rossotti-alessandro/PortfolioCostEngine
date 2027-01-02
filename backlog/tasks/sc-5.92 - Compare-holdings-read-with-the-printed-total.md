---
id: SC-5.92
title: Compare the holdings read with the total the statement prints
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.92-printed-total"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/329"
created_date: "2027-01-02 04:27"
updated_date: "2027-01-02 04:27"
labels:
  - extraction
dependencies: [SC-5.91]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/totals.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/analysis.py
  - backend/tests/test_printed_total.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a statement read only in part says so, because the sum of its holdings is compared with its printed total.

## Description

### Context
Layout rules carry over little to new documents. On the blind set h27 parts of statements were missed and nothing told the analyst.
The analysis already had the check, but the reader found a printed total on only 3 of 19 real statements.

### User Flow Impact
- The existing check "holdings add up to the statement total" now works on most statements. When it fails, the analyst sees how
  much is missing.
- Totals in whole units may differ by half a unit for each holding.

### Performance / Efficiency Impact
None: it reads lines already in memory.

### Proposed Approach
- `totals.find` prefers a printed total that agrees with the holdings, else the largest one with a clear label (EN, DE, FR, IT)
- a plain "Total" that disagrees counts only when it is printed twice and is not below what was read
- a total that disagrees is given only when all holdings are in one currency

### Risks & Follow-ups
- a document with several portfolios can name the total of one of them: a false warning, never a changed figure
- next: use an exact total as the proof for rows that prove nothing by themselves

## Acceptance Criteria

- [x] #1 a printed total is found on 18 of 19 statements of h25 to h27 (used sets), 3 before
- [x] #2 a difference is a failed check, never a changed holding
- [x] #3 synthetic tests for each rule

## Outcome

Printed total found on 18 of 19 whole statements. Where it agrees it is right. Where it disagrees, lines are really missing, such as
two cash lines, or trades not settled. Holdings are not changed by this story.

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.92-printed-total | 1ff17ef8 | 2027-01-02 | total finder, check, tests |
