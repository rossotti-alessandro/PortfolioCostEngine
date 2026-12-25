---
id: SC-5.74
title: Prove the currency of a holding, read more client statements
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.74-client-statements"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/277"
created_date: "2026-12-24 23:30"
updated_date: "2026-12-24 23:53"
labels:
  - extraction
dependencies: [SC-5.73]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_holdings_reader.py
  - backend/tests/test_currency_misreads.py
  - backend/tests/test_real_documents.py
  - docs/research/GOLD_SET.md
spec_ref: docs/research/GOLD_SET.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a holding shows a currency only when the page proves it, and more client statements are read.

## Description

### Context
On the fresh set h20 the reader (SC-5.73) showed 62 of 192 holdings in a wrong currency: the currency of the price
("CAD 17,090") was taken for the value, and "$" was taken for US dollars on Australian and Canadian documents.

### User Flow Impact
A currency that is not proven is empty and goes to a person, instead of a wrong one that nothing flags.

### Performance / Efficiency Impact
None.

### Proposed Approach
The currency of a value is the one its column title names, else the one on a row where quantity times price is the value,
else the heading above ("HKD" on a line of its own), else the only currency the document prints. "$" is a US dollar only
in a document that names it or prints something American (FINRA, SIPC, CUSIP, a ZIP code). Also: three rows with one same
exchange rate prove a foreign price; the subtotal of a group of one, a row of zeros and a purchase date are no holdings;
statements of the form "Total 35 holdings as of" are read; the date after "zum", "au", "as at" is the statement date.

### Risks & Follow-ups
- More holdings enter the portfolio value. Some dollar amounts now wait for a person, fees included.
- Whole fund reports that are taken for a price list lose their holdings: own story.
- A proposal with a current and a proposed portfolio lists both.
- Not read: tables that are pictures on a page with text; names printed over several lines (ibkr options, msrb).

## Acceptance Criteria

- [x] #1 no holding with a wrong currency on the practice part, h18, h19 and h20
- [x] #2 holdings found on those parts do not go down
- [x] #3 no fee figure is lost on the 502 practice pages

## Implementation Notes

None.

## Outcome

- **Status**: completed

Not fresh numbers, h19 and h20 were used to write this. Client reports h20 52 -> 65 of 86, h19 49 -> 83 of 87; fund
reports h20 140 -> 149 of 166, h19 213 -> 216 of 218. Wrong currencies: 0 on every part, also with whole h20 documents.
Statement dates right: h19 1 -> 7 of 7, h20 2 -> 11 of 13. Practice 85 of 86 and h18 50 of 78, unchanged. Fees on the 502
practice pages unchanged. The next claim needs a new set.

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.74-client-statements | 27a6526 | 2026-12-24 | proven currency, more layouts, dates, tests |
