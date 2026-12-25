---
id: SC-5.82
title: An amount whose currency is unknown is never counted as CHF
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.82-unknown-currency"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/300"
created_date: "2026-12-25 03:35"
updated_date: "2026-12-25 02:45"
labels:
  - finance
  - extraction
dependencies: [SC-5.80]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/analysis.py
  - backend/src/pce/api.py
  - backend/src/pce/extraction/models.py
  - backend/tests/test_unknown_currency.py
  - frontend/src/components/DocumentCurrency.tsx
  - frontend/src/pages/Documents.tsx
  - frontend/src/pages/Review.tsx
  - frontend/tests/e2e/currency.spec.ts
spec_ref: docs/research/FEE_TAXONOMY.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/frontend.md"]
---

> **One-liner**: when a document does not say its currency, its amounts wait outside every total until a person says it.

## Description

### Context
The reader leaves the currency empty when the page does not prove it (SC-5.74). The conversion to CHF then took an
empty currency for CHF, so a dollar statement could enter the total as francs. Nobody could set the currency.

### User Flow Impact
The document asks "Which currency is it?" once, on its row. One answer fills every amount without a currency. A single
value can get its currency when it is corrected.

### Performance / Efficiency Impact
None.

### Proposed Approach
No currency means not converted, like a currency without a rate. A failing check says how many amounts wait. A currency
that was read is never changed by the choice, and the choice stays when the document is read again.

### Risks & Follow-ups
Totals get smaller on statements without a printed currency until a person answers. That is intended: they were wrong
or unproven before.

## Acceptance Criteria

- [x] #1 an amount without a currency is in no total and a failing check names it
- [x] #2 one choice fills the gaps of a document, survives a new reading, and is in the activity log
- [x] #3 a row that prints another currency than the document is not filled by that choice
- [x] #4 the currency of one value can be corrected and undone
- [x] #5 a bank whose holdings are not valued shows "Not valued yet", not CHF 0

## Implementation Notes

No formula changed. Shared contract touched: `DocumentProfile.currency_chosen`, optional.

## Outcome

- **Status**: completed

Tested on the server and in the browser with a synthetic statement: three holdings without a currency are not valued,
and count after "CHF" is chosen. The existing tests, demo totals included, did not change.

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.82-unknown-currency | cc0a8de | 2026-12-25 | totals, choice, screen, tests |
