---
id: SC-5.46
title: Round 4 fee layout fixes (units, price scales, cost grids)
status: Done
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.46-round4-layout-fixes"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/176"
created_date: "2026-12-18 02:30"
updated_date: "2026-12-18 02:14"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/src/pce/extraction/layout.py
  - backend/src/pce/extraction/numbers.py
  - backend/tests/**
  - data/gold/tune/**
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: the local extractor reads more fee layouts it had never seen (units in their own cell, price scales by volume band, per-fund cost grids), measured on a fresh set of 34 public pages.

## Description

### Context
Round 1-3 fixes (SC-5.44) raised the old held-out set to 86.5%, but a fresh set of 34 public pages (h2) scored
only 72%: the old held-out set had been used too often. h2 was measured once and then added to the tuning pages
(data/gold/tune, ids h2-...). Three Fable 5.2 engineers each took one layout cause; an integrator merged them.

### User Flow Impact
More fee figures found with the right label on price lists and cost reports; fewer confident wrong figures.

### Performance / Efficiency Impact
No measurable impact (same passes over the page).

### Proposed Approach
1. Units, currencies and limits printed in the cell after a number (finder.py), basis points, "CHF 120/180".
2. Price scales by volume band, nested group labels, page columns split under full-width titles (finder.py).
3. Cost grids: padding blanks over digits (layout.py), bare integers in money columns, per-fund cost rows,
   section titles from repeated header rows, "% of investment" headers.

### Risks & Follow-ups
Each fix has a synthetic test. Gains on fresh pages are smaller than on tuning pages (see Outcome); the
remaining misses are a long tail of layouts.

## Acceptance Criteria

- [x] #1 tuning pages found up and sure-but-wrong down, gold dev half and ocrbench not lower
- [x] #2 a second fresh set (h3, 34 pages, 21 issuers never seen) measured once, before vs after

## Implementation Notes

Stacked on #173 (tune set), #174 (SC-5.44) and #175 (SC-5.45). Engineers never saw h3.

## Outcome

- **Status**: completed

| Set (digital, found / sure-but-wrong) | Start (main + open PRs) | After rounds 1-3 | After round 4 |
|---|---|---|---|
| Tuning pages (135, 4,408 figures) | — | 3,756 (100) | 4,152 (18) |
| Gold dev half (701) | — | 659 (3) | 664 (3) |
| ocrbench (813) | — | 786 (2) | 787 (1) |
| Fresh set h3 (34 pages, 1,445 figures) | 51.4% (45) | 63.9% (54) | 67.0% (53) |

On h3, page mean 59.7% -> 72.5% -> 75.0%, median page 64% -> 85% -> 85%. Losses concentrate on a few layouts
(Banor cost grid, BIL foreign-market tables, Rahn+Bodmer, Banco BPM).

## Issues Encountered

None blocking.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.46-round4-layout-fixes | 1f31984 | 2026-12-18 | ignore padding blanks drawn over a digit |
| claude/sc-5.46-round4-layout-fixes | b64504c | 2026-12-18 | split page columns under a full-width title |
| claude/sc-5.46-round4-layout-fixes | e20866d | 2026-12-18 | read the unit printed in the cell after its number |
| claude/sc-5.46-round4-layout-fixes | bfb856a | 2026-12-18 | read bare integers of a money column as amounts |
| claude/sc-5.46-round4-layout-fixes | 79925e5 | 2026-12-18 | read band rows of a price scale as fees |
| claude/sc-5.46-round4-layout-fixes | 6186f7d | 2026-12-18 | keep a large-font title in one cell |
| claude/sc-5.46-round4-layout-fixes | 7bf804d | 2026-12-18 | included and on-request cells mark a price column |
| claude/sc-5.46-round4-layout-fixes | c3f6f05 | 2026-12-18 | read section titles from repeated header rows |
| claude/sc-5.46-round4-layout-fixes | f7980b9 | 2026-12-18 | keep per-fund cost rows in fee columns |
| claude/sc-5.46-round4-layout-fixes | e947f25 | 2026-12-18 | read "CHF 120/180" as two amounts of one currency |
| claude/sc-5.46-round4-layout-fixes | 1ea7613 | 2026-12-18 | keep a group label that wraps alone under its row |
| claude/sc-5.46-round4-layout-fixes | a7ac1ea | 2026-12-18 | read basis points written out as a unit |
| claude/sc-5.46-round4-layout-fixes | fb7847e | 2026-12-18 | read "% of investment" header as a percent column |
| claude/sc-5.46-round4-layout-fixes | 22f52b5 | 2026-12-18 | superscript footnote marks are no figures |
| claude/sc-5.46-round4-layout-fixes | c54b5d0 | 2026-12-18 | row label that states limits still labels its rate |
| claude/sc-5.46-round4-layout-fixes | f524b41 | 2026-12-18 | match "gain" and "loss" as whole words only |
| claude/sc-5.46-round4-layout-fixes | b057a7d | 2026-12-18 | split a price table from running text beside it |
| claude/sc-5.46-round4-layout-fixes | dfc340b | 2026-12-18 | strategy name Kapitalgewinn is no gain veto |
