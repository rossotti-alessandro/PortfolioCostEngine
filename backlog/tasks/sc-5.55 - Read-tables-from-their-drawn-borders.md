---
id: SC-5.55
title: Read tables from their drawn borders
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.55-drawn-tables"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/189"
created_date: "2026-12-24 03:30"
updated_date: "2026-12-24 03:19"
labels:
  - extraction
dependencies: [SC-5.54]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/ruled.py
  - backend/src/pce/extraction/tablemodel.py
  - backend/src/pce/extraction/numbers.py
  - backend/src/pce/extraction/parsers.py
  - backend/tests/**
  - data/gold/tune/**
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: where a page draws its table borders, each figure takes its row, column, section and unit from the printed cells; a table continued on the next page keeps its header.

## Description

### Context
After SC-5.54, 574 practice figures were still missed, 351 of them on Danish and Polish pages. Nearly all stood in tables
with drawn borders: a header wrapped over four lines, a label beside a stack of figures, a "kr. 554" amount. The reader
worked on text lines and lost the cells. Ale (24 Dec): keep improving accuracy.

### User Flow Impact
More fees with the right row and column in price books and cost sheets. Figures found only by this step go to review.

### Performance / Efficiency Impact
About 0.15-0.2 s per page (measured: 5 pages 1.0 s, 34 pages 5.1 s). No model, no new dependency (pdfplumber, MIT).

### Proposed Approach
1. `ruled.py`: cells from pdfplumber's ruling lines, words from the page as the app read it; `context()` returns the
   table model's `Context`, so `tablemodel.enrich` and `locate` are reused.
2. A table without a header takes the header of the page before when its column borders are the same.
3. A rate with a floor in one cell ("0,3% ..., nie mniej niż 50,00 zł") is a fee mention for review.
4. "kr. 554" is money; the currency stays empty until a header names DKK, SEK or NOK.

### Risks & Follow-ups
- Tables without drawn borders gain nothing.
- The carried header cannot show on the gold pages, which are single pages.

## Acceptance Criteria

- [x] #1 practice pages found up, sure-but-wrong not up, no page worse
- [x] #2 fresh set h10 measured once, before vs after
- [x] #3 synthetic tests for wrapped headers, stacked figures, carried headers, krone amounts

## Implementation Notes

Fresh set h10: 41 public pages, 24 new issuers, 1,274 figures, drafted by Opus 5.6 only, never opened while tuning.

## Outcome

- **Status**: completed

| Set (digital, table model and linker on, found / sure-but-wrong) | Before (main 98c050e) | After |
|---|---|---|
| Practice and regression pages (502, 14,697 figures) | 14,116 (21) | 14,403 (21) |
| Of these, the 37 h9 pages (1,444) | 1,054 (1) | 1,328 (1) |
| Fresh h10 (41 pages, 1,274), run once | 1,206 = 94.7% (18) | 1,215 = 95.4% (12) |

h10 gain: 95% interval 0.0 to +1.9 points, so small and not certain; no page worse. After, h10 is at 488/499 on
DE/FR/IT/EN pages. A 5-page Polish fund list goes from 15 to 73 fee figures because its header is carried over.

## Issues Encountered

Two values in one cell ("1,000 1.00%") first shared the "%" sign; fixed, with a test.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.55-drawn-tables | f17298d | 2026-12-24 | fresh set h9 joins the tuning pages |
| claude/sc-5.55-drawn-tables | ae77ab4 | 2026-12-24 | cells from drawn borders, krone amounts |
| claude/sc-5.55-drawn-tables | c043bd0 | 2026-12-24 | drawn cells also name the linker's figures |
| claude/sc-5.55-drawn-tables | d4b73cf | 2026-12-24 | carried headers, tests |
