---
id: SC-7.27
title: Missing cost types: spreads, structured margin, withholding tax, retrocessions
status: "Done"
assignee: []
owner: "Add missing cost types to engine"
model: "claude-opus-5-5"
progress: 100
branch: "claude/project-thread-jg4t8z"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/112"
created_date: "2026-12-03 10:50"
updated_date: "2026-12-03 11:09"
labels:
  - finance
dependencies: []
parent_task_id: SC-7
priority: P1
paths_owned:
  - backend/src/pce/finance/implicit.py
  - backend/src/pce/finance/checklist.py
  - backend/src/pce/analysis.py
  - backend/src/pce/report.py
  - backend/tests/test_checklist.py
  - backend/tests/test_implicit.py
  - frontend/src/lib/it.ts
  - frontend/src/lib/i18n.test.ts
  - backlog/tasks/sc-16.4*
  - docs/research/SOURCE_REGISTER.md
  - docs/research/COST_PROTOCOL.md
spec_ref: docs/research/COST_PROTOCOL.md
rule_refs: [".claude/rules/finance.md"]
---

> **One-liner**: Estimate bid/ask spreads and bond mark-ups per trade, give structured products without a KID a sourced cost range, and list unreclaimed withholding tax and undisclosed retrocessions, so a prospect's costs are not understated.

## Description

### Context
Ale (2026-12-03) asked why FeeLens leaves out some costs and whether they can be added. Code check on main
(080c1b5):

- Fund performance fees: already counted from the KID (`FUND_PERFORMANCE`), mandate performance fees too.
- Retrocessions: read only when a bank's ex-post report prints them (`RETRO_RECEIVED`, info check). Not
  added on purpose: they are paid out of the fund's ongoing charge. Nothing says when a bank holding funds
  does not disclose them.
- Bid/ask spread and bond mark-up: a hidden-cost row that always says "not estimated": no sourced band.
- Structured product issuer margin: from the KID or termsheet; without one the product is an unknown with
  no range.
- Unreclaimed withholding tax: fee code in the taxonomy, no engine path; the documents read today carry no
  dividends or tax withheld.

This story absorbs SC-16.4 (spreads), which is closed as a duplicate.

### User Flow Impact
The hidden-cost box gains spread and structured-product ranges with their sources, and rows for
withholding tax; the checks list says when a bank holding funds has not disclosed its retrocessions.
Headline totals do not change.

### Performance / Efficiency Impact
Negligible: per-trade and per-position arithmetic, no network.

### Proposed Approach
1. Half-spread bands per asset class, each from a recorded public source (SOURCE_REGISTER): equities ESMA
   TRV 2/2025 chart 7; ETFs Borsa Italiana ETFplus spread analysis October 2026; bonds MSRB/TRACE 2025
   effective spreads. Trade value × band, annualised like the other trade rows; funds at NAV carry no
   spread; unknown asset class stays not estimated.
2. Structured product with an unknown KID cost: position value × ESMA 2026 SRP summary cost indicator,
   10th to 90th percentile of the three largest payoff types (0.20 % to 1.60 % a year).
3. Unreclaimed withholding tax: listed for invested holdings with a foreign ISIN, needs the tax statement.
   No band: it depends on dividends, residence and treaty, none of which the documents show.
4. Retrocessions: info check per bank that holds funds or structured products and reports none.

### Risks & Follow-ups
- Bond band is US TRACE data; European OTC bond mark-ups are not published. Replace when a European source
  exists. Chart readings (ESMA) are ±0.1 pp.
- Withholding-tax measurement needs a tax-statement parser: follow-up story.

## Acceptance Criteria

- [x] #1 Each trade with a known asset class gets a spread range citing its source; unknown asset class stays not estimated; fund trades add no spread.
- [x] #2 A structured product whose KID cost is unknown gets a range row; one with a KID does not.
- [x] #3 Withholding tax row for foreign invested holdings, not estimated, never a number without a source.
- [x] #4 Retrocession info check when funds are held and none are reported; none when reported.
- [x] #5 Headline totals unchanged on every existing test.

## Implementation Notes

- `finance/implicit.py`: `HALF_SPREAD`, `SP_COST_PA`, `spread_range()`. `finance/checklist.py`: `_spread_row()`, structured and withholding-tax rows, new `unpriced` argument (ISINs with an unknown KID entry cost, from `analysis.py`).
- `analysis.py`: `retro_unknown:<bank>` info check. `report.py`: PDF hidden-cost line names spreads and structured products. IT labels and check messages in `frontend/src/lib/it.ts`.
- `test_implicit.py` stamp-duty case: the hidden range high now also holds the equity trade's half-spread (275.00 = 195.00 + 80.00); totals unchanged.

## Outcome

- **Status**: Done
- Spreads per trade (equities, ETFs, bonds; funds 0), structured products without a KID 0.20-1.60 % a year, foreign withholding tax listed (not estimated), retrocession disclosure check. Totals unchanged; every band in SOURCE_REGISTER.md.
- Not done, no source: a retrocession % band; a measured withholding-tax figure (needs a tax-statement parser, follow-up).

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-jg4t8z | ae0f6fa | 2026-12-03 | spread, structured margin, withholding tax, retrocession check |
| claude/project-thread-jg4t8z | c0ecfc5 | 2026-12-03 | client PDF wording without "margin" |
