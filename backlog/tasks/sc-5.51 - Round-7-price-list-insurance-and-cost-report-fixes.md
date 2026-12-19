---
id: SC-5.51
title: Round 7 price-list, insurance and cost-report fixes
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.51-round7-fixes"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/182"
created_date: "2026-12-19 17:20"
updated_date: "2026-12-19 17:14"
labels:
  - extraction
dependencies: [SC-5.48]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/src/pce/extraction/layout.py
  - backend/src/pce/extraction/tablemodel.py
  - backend/tests/**
  - data/gold/tune/**
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: more fee figures read right on Swiss, EU and Italian price lists, insurance product sheets, ex-post and cost reports; measured once on a fresh set of 20 public pages.

## Description

### Context
After round 6 (SC-5.48) the app found 94.0% of figures on 280 tuning pages (the fresh sets h5 and h5b joined them).
Ale (19 Dec): keep improving accuracy with more real documents and benchmarks. Three Fable 5.2 engineers each took one
cause group; an integrator merged them.

### User Flow Impact
More figures found with the right label; fewer confident wrong figures.

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
1. Price lists (CH/EU): values with tax or third-party costs on top are prices; landscape spreads cut into pages and columns; parent title kept above a title without fee words; multi-line bracket notes are not titles.
2. Cost reports and insurance: reduction-in-yield wordings (IT/FR) as cost rows; bare figures typed by the unit printed over their column; bare "%" sub-header as grid column unit; large negative debits kept on statement rows.
3. Italian price lists: wrapped row-label words are not column titles; column title kept past rows of other columns; amounts split after the currency joined; large minimum fees kept on a Minimum row.

### Risks & Follow-ups
- Gold counts VAT rates on price lists as fee figures; product decision pending before tuning further.
- Document-type accuracy unchanged (74%): more pages to the tariff parser still costs figures.
- Remaining: bare-number grids continued from the previous page, tier band headers in labels, figures in prose.

## Acceptance Criteria

- [x] #1 tuning pages found up and sure-but-wrong down, gold dev half and ocrbench not lower, no page worse
- [x] #2 fresh set measured once, before vs after, no page worse

## Implementation Notes

Based on the SC-5.48 branch (PR #180). Fresh set h6 (thread "Expand real-document tests and benchmarks", 20 pages,
10 issuers, 359 figures) was never shown to the engineers.

## Outcome

- **Status**: completed

| Set (digital, found / sure-but-wrong; table model on) | Before (round 6) | After (round 7) |
|---|---|---|
| Tuning pages (280, 9,629 figures) | 9,050 (63) | 9,231 (46) |
| Gold dev half (701) | 679 (2) | 680 (1) |
| ocrbench (813) | 802 (0) | 802 (0) |
| Fresh set h6 (20 pages, 359 figures) | 79.7% (8) | 85.5% (2) |

No page worse on any set. Insurance product sheets 86 -> 106/119, ex-post 16 -> 24/26, Italian price lists 1,232 -> 1,303/1,338.

## Issues Encountered

h6 is small (20 pages); its interval is wide.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.51-round7-fixes | 1a5b2c5 | 2026-12-19 | fresh sets h5 and h5b join the tuning pages |
| claude/sc-5.51-round7-fixes | f660a18 | 2026-12-19 | round 7 fixes (13 commits, last) |
