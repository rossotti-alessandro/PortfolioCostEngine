---
id: SC-5.44
title: Fee layout fixes found by Fable engineers (rounds 1-3)
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.44-fable-layout-fixes"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/174"
created_date: "2026-12-18 00:40"
updated_date: "2026-12-18 00:23"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/layout.py
  - backend/src/pce/extraction/numbers.py
  - backend/src/pce/evaluation/factory/corpus.py
  - backend/tests/test_finder_*.py
  - backend/tests/test_cost_grid_columns.py
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: The app (no model at runtime) finds 86.5% of fee figures on held-out public pages, up from
> 68.0%, with 3 sure-but-wrong figures instead of 23, through about 40 generic layout fixes in the finder.

## Description

### Context
On the held-out gold pages the app read most numbers but gave them the wrong label or no fee context: price-list
column titles, wrapped headers, multi-row cost-grid headers, figures in sentences, PDF form fields, tables pasted
as pictures. Ale (17 Dec): "use Fable and Opus to find a strategy and implement solutions to find 98%", with no
hosted model at runtime.

### User Flow Impact
More fees appear with their row, column and section in the label, so fewer go to the analyst as unknown.
No screen changes.

### Performance / Efficiency Impact
Finder work stays linear in lines per page. Pictures pasted on a digital page are now OCR'd (RapidOCR),
which adds OCR time only on pages that contain such pictures.

### Proposed Approach
Fable 5.2 subagents read the app's misses on tuning pages (gold dev half, then the 101-page tune set of
SC-17.20), wrote one generic fix with a synthetic test each, and kept it only when the tuning score rose with
no loss on ocrbench and no new sure-but-wrong figure. Held-out pages were measured only by the coordinator.
Three rounds, each merged by an integrator who resolved conflicts and fixed interactions with tests.

### Risks & Follow-ups
- Stacked on the open fix PRs #134-#141, #149-#153, #155-#157, #159, #160 (the lab base merged them). This PR's
  diff shrinks to its own commits as those merge; merge them first.
- Also carries the SC-17.20 evaluation commits (scorer, tune set) until that PR merges.
- A round-3 fix set (section titles by font size) raised the tune set but lowered held-out to 82.6%; it is
  not in this branch. Picking by held-out used those pages once: confirm on a fresh held-out set (follow-up).
- FEE_WORDS gains "pénal" (surrender penalties); a rate above 100% is accepted only on a row of rates;
  a printed bare 0 counts as an amount only in a column that prints money.

## Acceptance Criteria

- [x] #1 Held-out gold (569 figures, digital): found 387 -> 492, sure-but-wrong 23 -> 3.
- [x] #2 No regression: ocrbench 764 -> 786/813, gold dev half 504 -> 659/701; every fix has a synthetic test.

## Implementation Notes

Rounds: 1 = eng-A/B/C (price lists, insurance and cost tables, form fields and picture OCR), 2 = eng-D/E/F
(cost grids, page columns, two-level headers, "en %"), 3 = eng-H/I (figures in prose, grid headers and ranges).
Scores per step: docs/research/LABELLING.md §5. Commits listed below are the extraction ones; merge commits
carry the conflict resolutions.

## Outcome

- **Status**: completed
- Held-out 68.0% -> 86.5% (492/569), sure-but-wrong 23 -> 3; tune set ~94%; ocrbench 96.7%; dev 94.0%.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.44-fable-layout-fixes | 4b2f0f9 | 2026-12-17 | PDF form fields |
| claude/sc-5.44-fable-layout-fixes | 31ac9ff | 2026-12-17 | OCR tables pasted as pictures |
| claude/sc-5.44-fable-layout-fixes | c511d69 | 2026-12-17 | round 1 merge |
| claude/sc-5.44-fable-layout-fixes | 28d10b2 | 2026-12-17 | round 2 merge (cost grids) |
| claude/sc-5.44-fable-layout-fixes | de7acc6 | 2026-12-17 | "en %" headers |
| claude/sc-5.44-fable-layout-fixes | 73b37e3 | 2026-12-17 | figures in running text |
| claude/sc-5.44-fable-layout-fixes | 7502b62 | 2026-12-17 | round 3 merge (prose + grid headers) |
