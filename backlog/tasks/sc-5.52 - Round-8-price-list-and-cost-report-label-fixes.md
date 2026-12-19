---
id: SC-5.52
title: Round 8 price-list and cost-report label fixes
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.52-round8-fixes"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/185"
created_date: "2026-12-19 20:30"
updated_date: "2026-12-19 20:07"
labels:
  - extraction
dependencies: [SC-5.51]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/verify.py
  - backend/src/pce/ai/providers.py
  - backend/src/pce/evaluation/factory/model_run.py
  - backend/src/pce/evaluation/labelling/hosted.py
  - backend/tests/**
  - data/gold/tune/**
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: more fee figures read with the right label on price lists (tier bands, rows without fee words, run-in titles) and cost reports (captions, section questions, prose sums); measured once on a fresh set of 38 public pages.

## Description

### Context
After round 7 (SC-5.51) the app found 95.5% of figures on 300 tuning pages (fresh set h6 joined them). Ale (19 Dec): keep
going. Three engineers took the causes the previous round named. Ale also asked (19 Dec) to stop using Fable; the lab
examples now name Opus 5.5 / Sonnet 5.5.

### User Flow Impact
More figures with the right label; fewer confident wrong figures. Price-list rows that name no fee are kept for review only.

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
1. Price lists (CH/EU): tier band labels carry their column title; worded band lower ends are not amounts; sub-titles keep the block opener; "in Prozent" columns type bare numbers as rates.
2. Cost reports: rate columns past 100 % down a grid; volatility-point units; year-like amounts on rows of amounts; period-title bands; table captions in the label-column header; numbered titles in body face; "ammontano a" sums; section questions of information sheets.
3. Italian/Spanish price lists: rows that name no fee kept for review when aligned with fee columns (new review reason fee_named_by_column_only); per-contract prices; band amounts in row labels; no 60-line cap on column titles; dash rows; run-in titles; colon parents over dash rows.

### Risks & Follow-ups
- New review reason fee_named_by_column_only has no frontend wording yet (frontend/src/lib/trail.ts).
- Gold convention conflict: ocrbench CIC "0,75" vs tune "0,99%" blocks the "% (sur 10 000 €)" header rule.
- Fresh set h7 did not gain: transfer from tuning pages to new issuers is now small at this level.

## Acceptance Criteria

- [x] #1 tuning pages found up and sure-but-wrong down, gold dev half and ocrbench not lower, no page worse
- [x] #2 fresh set measured once, before vs after, no page worse

## Implementation Notes

Based on main after #183 (SC-5.50 linker). Fresh set h7 (thread "Expand real-document tests and benchmarks", 38 pages,
20 documents, 930 figures); the engineers never saw it. That thread had scored main on it once (totals only).

## Outcome

- **Status**: completed

| Set (digital, found / sure-but-wrong; table model on) | Before (main) | After (round 8) |
|---|---|---|
| Tuning pages (300, 9,988 figures; linker off) | 9,538 (48) | 9,668 (36) |
| Gold dev half (701) | 680 (1) | 683 (1) |
| ocrbench (813) | 802 (0) | 802 (0) |
| Fresh set h7 (38 pages, 930 figures; linker on) | 93.2% (2) | 93.3% (1) |

No page worse on any set.

## Issues Encountered

Gains on tuning pages (+1.3 points) did not transfer to h7 (+0.1 points).

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.52-round8-fixes | c1dd59e | 2026-12-19 | fresh set h6 joins the tuning pages |
| claude/sc-5.52-round8-fixes | 969ff2a | 2026-12-19 | round 8 fixes (last engineer commit) |
