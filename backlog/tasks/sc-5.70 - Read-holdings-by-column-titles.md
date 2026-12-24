---
id: SC-5.70
title: Read the holdings of any statement by its column titles
status: "In Progress"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 90
branch: "claude/sc-5.70-holdings-reader"
pr: ""
created_date: "2026-12-24 22:00"
updated_date: "2026-12-24 22:30"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/vocab.py
  - backend/src/pce/evaluation/holdings.py
  - backend/src/pce/analysis.py
  - backend/tests/test_holdings.py
spec_ref: docs/research/GOLD_SET.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: holdings are read from statement layouts the app was not built for, and only when the page's own arithmetic proves them.

## Description

### Context
On public sample statements the app found 21 of 167 holdings (GOLD_SET.md section 7). It needed an ISIN column or a
fixed "Quantity, Price, Value" header. Every percentage the client reads is divided by the value of the holdings.

### User Flow Impact
Holdings, tickers, currency and statement date appear for more banks. A combined file (holdings and cash movements)
keeps both.

### Performance / Efficiency Impact
About 10 ms a page, no model.

### Proposed Approach
Find the column titles, assign the figures under them, and keep a row only when quantity times price (per unit, per 100,
or with a printed multiplier, plus accrued interest) gives the printed value, or when a list of balances agrees with its
printed shares or subtotals. Purchase lots, subtotals, movements and allocations are not holdings.

### Risks & Follow-ups
- Changes totals: more holdings enter the portfolio value, and debits in a combined statement count as billed costs.
- Not read: tables without a price column, prices in another currency than the value, bonds without a price.

## Acceptance Criteria

- [x] #1 practice pages: holdings found rise from 19 of 86, wrong ones do not
- [x] #2 no practice page loses a fee
- [x] #3 one run on the held-out pages, on a frozen commit, totals only

## Implementation Notes

`pce.evaluation.holdings` now takes the code from `extra.code` (ticker, CUSIP, valor) or the ISIN.

## Outcome

- **Status**: in progress

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
