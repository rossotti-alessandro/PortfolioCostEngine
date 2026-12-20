---
id: SC-5.53
title: Round 9 label context and missing-text OCR
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.53-round9-labels-and-ocr"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/186"
created_date: "2026-12-20 17:00"
updated_date: "2026-12-20 16:23"
labels:
  - extraction
dependencies: [SC-5.52]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/bands.py
  - backend/src/pce/extraction/finder.py
  - backend/src/pce/extraction/layout.py
  - backend/src/pce/extraction/linker.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/evaluation/labelling/context.py
  - backend/tests/**
  - data/gold/tune/**
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: fee labels gain the column-band header, label-column title and group row the app's own lines show, the linker's header words join figures it confirms, and text drawn as vector outlines or split by OCR is read; measured once on a fresh set of 33 public pages.

## Description

### Context
After round 8 (SC-5.52) two thirds of the remaining misses on 338 tuning pages had the right value but a label missing a
column, row group or section. Ale (20 Dec): continue, toward 98%. Two Opus 5.5 engineers: one generic label mechanism, one
for text that is not in the text layer.

### User Flow Impact
More figures carry the right label; figures read by OCR from outline/picture text go to review.

### Performance / Efficiency Impact
Outline detection ~3 ms per page; OCR of an outline band ~4 s, only on pages that have one.

### Proposed Approach
1. New post-pass extraction/bands.py after the table-model step: append the band header over the figure, the band header of the column to its left, the label-column title and the group row above, only words the label lacks. Original label kept in extra.label_rule. Band readers moved from evaluation/labelling/context.py.
2. linker.extras merges its header words into facts another step already reported (same fact, same value).
3. Bare figures under a lone "%" row label or band header are rates; "Comm. %" cells; "%2" as "%".
4. OCR-split words rejoined on OCR lines; digital pages: small filled glyph outlines without chars are OCR'd through the picture-OCR path.

### Risks & Follow-ups
- Pages in languages the vocabulary does not cover (Portuguese, Polish, Swedish) read zero figures on the fresh set: next story.
- Same value printed several times: fewer facts than figures (dedupe by value).
- Per-mille / bps facts cannot pair with rate gold (scorer/fact model decision).

## Acceptance Criteria

- [x] #1 tuning pages found up, sure-but-wrong not up, gold dev half and ocrbench not lower, no page worse
- [x] #2 fresh set measured once, before vs after, no page worse

## Implementation Notes

Based on main after #185. Fresh set h8 (thread "Expand real-document tests and benchmarks", 33 pages, 17 new issuers,
821 figures, gold drafted by Opus 5.5 only); engineers never saw it.

## Outcome

- **Status**: completed

| Set (digital, table model on, found / sure-but-wrong) | Before (main) | After |
|---|---|---|
| Tuning pages, linker off (338, 10,918) | 10,520 (38) | 10,604 (37) |
| Tuning pages, linker on | 10,641 (20) | 10,753 (20) |
| Gold dev half, linker on (701) | 688 (0) | 694 (0) |
| ocrbench, linker on (813) | 805 (0) | 806 (0) |
| Fresh h8, linker on (33 pages, 821) | 62.9% (2) | 65.3% (1) |

No page worse. On h8, 7 pages (Portuguese, Polish, Swedish; 247 figures) read zero figures before and after; on the other 26 pages 89.9% -> 93.4%.

## Issues Encountered

The read cache in var/factory/reads can be older than layout code; engineers re-read their pages before scoring.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.53-round9-labels-and-ocr | 05bc2e7 | 2026-12-19 | fresh set h7 joins the tuning pages |
| claude/sc-5.53-round9-labels-and-ocr | d1668de | 2026-12-20 | label context from bands and linker |
| claude/sc-5.53-round9-labels-and-ocr | 11004d1 | 2026-12-20 | OCR of outline text and split words |
