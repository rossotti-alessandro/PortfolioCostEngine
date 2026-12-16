---
id: SC-5.32
title: Read amounts with ‘ separators and without footnote markers
status: "In Progress"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-5"
progress: 5
branch: "claude/sc-5.32-amount-separators-footnotes"
pr: ""
created_date: "2026-12-16 21:05"
updated_date: "2026-12-16 21:00"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/layout.py
  - backend/tests/test_layout_amounts.py
spec_ref: docs/research/QA_JUDGE.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: Price lists that print "CHF 2‘500" or "CHF 100,000³" are read as 2,500 and 100,000, not 2 and 100.0003.

## Description

### Context

The SC-9.14 wide run on real public documents (docs/research/QA_JUDGE.md) found two ways a printed
amount is cut or inflated before any parser sees it:

- EFG Bank price list, page 3: "Minimum CHF 2‘500 p.a." uses U+2018 as the thousands mark. The
  amount regexes in `vocab.AMOUNT` and `parsers._CCY_AMOUNT` know `'` and `’` only, so four mandate
  minimums were stored as CHF 2.
- Vontobel price lists: "CHF 100,000³" has a superscript footnote marker glued to the amount in the
  text layer ("100,0003"), stored as 100.0003; "CALL DEPOSITS3" labels carry the same marker.

### User Flow Impact

The analyst sees the minimum as printed. A wrong minimum no longer reaches the cost total.

### Performance / Efficiency Impact

No measurable impact: one character map per cell and one size attribute per word.

### Proposed Approach

1. `layout._group`: map apostrophe look-alikes between digits (‘ ʼ ′ ´) to ’, so every reader and
   regex downstream sees one thousands mark.
2. `layout._digital_lines`: read the font size with each word; drop a 1-2 digit word printed
   smaller than the word it touches and raised above its baseline (a footnote marker).
3. Diff every specimen's lines and facts before and after; review each change.

### Risks & Follow-ups

Footnote markers in scans and photos (OCR) are not covered: OCR has no font size.

## Acceptance Criteria

- [ ] #1 EFG price list: the mandate minimums read CHF 2,500; Vontobel minimums read CHF 100,000 and 500,000.
- [ ] #2 Unit tests for both rules; a corpus diff shows no other value changed for the worse.

## Implementation Notes

## Outcome

- **Status**: completed

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
