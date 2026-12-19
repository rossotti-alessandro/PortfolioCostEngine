---
id: SC-5.48
title: Round 6 fee layout and document-type fixes
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.48-round6-fixes"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/180"
created_date: "2026-12-19 15:20"
updated_date: "2026-12-19 15:04"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/src/pce/extraction/numbers.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/vocab.py
  - backend/tests/**
  - data/gold/tune/**
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: more fee figures read right on Italian price lists, cost reports and insurance cost tables, and the document type is recognised on inner pages; measured on two fresh sets of 76 public pages.

## Description

### Context
After round 5 (SC-5.47) the app found 95.4% of figures on the tuning pages but 87.6% on fresh pages from banks it never saw.
Ale (19 Dec): keep improving accuracy with more real documents and benchmarks. Three Fable 5.2 engineers each took one cause;
an integrator merged them. The previous fresh sets h3 and h4 join the tuning pages.

### User Flow Impact
More figures found with the right label; fewer confident wrong figures; fewer documents left "unclassified".

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
1. Italian price lists: wrapped price cells, units written as words (centesimi, per mille), "ogni 100 Euro" base, dividend-handling charges, mid-height group labels.
2. Cost reports and insurance: inducement words, cost-effect-on-return rows, insurance premium words, word ranges, numbered-section tables.
3. Parser/finder agreement keeps the finder's section and column in the evidence; agreement only on the same reading.
4. Document-type classification of inner pages (PRIIPs headings, ex-ante cost wording, price-list titles and row shapes).

### Risks & Follow-ups
- New fee words (Vergütung, insurance premium) can add candidates on unseen layouts; watched in the next fresh set.
- Classification now runs the tariff parser on more pages; the agreement fix keeps that safe on the tuning pages.
- Remaining weak families on fresh pages: insurance product sheets, ex-post reports, Italian price lists, EU price lists.

## Acceptance Criteria

- [x] #1 tuning pages found up and sure-but-wrong down, gold dev half and ocrbench not lower
- [x] #2 two fresh sets measured once, before vs after, no page worse

## Implementation Notes

Base is main after #177. Unseen sets: h5b (this thread, 35 pages, 21 issuers, 1,304 figures) and h5 (thread "Expand
real-document tests and benchmarks", 41 pages, 1,206 figures). Engineers never saw them.

## Outcome

- **Status**: completed

| Set (digital, found / sure-but-wrong; table model on) | Before (round 5) | After (round 6) |
|---|---|---|
| Tuning pages (204, 7,119 figures) | 6,793 (38) | 6,919 (18) |
| Gold dev half (701) | 676 (3) | 679 (2) |
| ocrbench (813) | 794 (1) | 802 (0) |
| Fresh set h5b (35 pages, 1,304 figures) | 86.5% (14) | 88.3% (16) |
| Fresh set h5 (41 pages, 1,206 figures) | 88.9% (21) | 90.4% (15) |

Both fresh sets together: 87.6% -> 89.3%, sure-but-wrong 35 -> 31; 9 pages better, none worse. Document type right on 295
pages 43.7% -> 74.2%.

## Issues Encountered

Gains on tuning pages transfer only partly to fresh pages (+1.7 points vs +1.8 on tuning).

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.48-round6-fixes | b3763b2 | 2026-12-19 | round 6 fixes for price lists, cost reports, doc type |
| claude/sc-5.48-round6-fixes | caf7d4d | 2026-12-19 | fresh sets h3 and h4 join the tuning pages |
